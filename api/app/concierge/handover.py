"""When the concierge hands a guest to a broker: tell the house's own systems.

Each step is independent and best-effort. A CRM outage must never stop the email, and none of it may
delay the guest's reply, so this runs in a background thread after the tool returns.
"""
import html
import logging
import threading
from datetime import datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from .. import houses, ledger
from ..db import conn
from ..integrations import oauth

log = logging.getLogger(__name__)
HUBSPOT = "https://api.hubapi.com/crm/v3/objects"
GCAL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
NOTE_TO_CONTACT = 202  # HubSpot's defined association type id, note -> contact
TIMEOUT = 15


def dispatch_in_background(house: dict, client_id, summary: str | None) -> None:
    threading.Thread(target=dispatch, args=(house["id"], client_id, summary), daemon=True).start()


def dispatch(house_id, client_id, summary: str | None) -> dict:
    house = houses.get(house_id)
    guest = ledger.get_client(str(client_id), house_id)
    if not house or not guest:
        return {}
    brief = briefing(guest, summary)
    done = {}
    for name, step in (("hubspot", push_hubspot), ("calendar", hold_calendar), ("email", email_house)):
        try:
            done[name] = step(house, guest, brief)
        except Exception:
            log.exception("hand-over step %s failed for house %s", name, house_id)
            done[name] = False
    if any(done.values()):
        with conn() as c:
            c.execute("update enquiries set broker_synced_at = now() where client_id = %s", (client_id,))
    return done


def briefing(guest: dict, summary: str | None) -> dict:
    e = guest.get("enquiry") or {}
    title = f"{guest.get('name') or 'A guest'}: {e.get('destination') or 'new request'}"
    lines = [
        ("Guest", guest.get("name")), ("Email", guest.get("email")), ("Telephone", guest.get("phone")),
        ("Home", guest.get("home_city")), ("Travels with", guest.get("party")),
        ("Kind", e.get("sector")), ("Where", e.get("destination")), ("When", e.get("dates")),
        ("Party", e.get("guests")), ("Budget (EUR)", f"{e['budget_eur']:,}" if e.get("budget_eur") else None),
        ("Wishes", e.get("wishes")),
    ]
    prefs = [p["text"] for p in guest.get("preferences") or []]
    if prefs:
        lines.append(("Preferences", "; ".join(prefs)))
    lines = [(k, str(v)) for k, v in lines if v not in (None, "")]
    text = (summary + "\n\n" if summary else "") + "\n".join(f"{k}: {v}" for k, v in lines)
    return {"title": title, "text": text, "lines": lines, "summary": summary}


def push_hubspot(house: dict, guest: dict, brief: dict) -> bool:
    token = oauth.access_token(house["id"], "hubspot")
    if not token:
        return False
    first, _, last = (guest.get("name") or "").partition(" ")
    props = {"email": guest.get("email"), "phone": guest.get("phone"), "firstname": first or None,
             "lastname": last or None, "city": guest.get("home_city"), "hs_lead_status": "OPEN"}
    props = {k: v for k, v in props.items() if v}
    with httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT) as http:
        contact_id = None
        for prop in ("email", "phone"):
            if props.get(prop):
                found = http.post(f"{HUBSPOT}/contacts/search", json={
                    "filterGroups": [{"filters": [{"propertyName": prop, "operator": "EQ", "value": props[prop]}]}],
                    "limit": 1})
                found.raise_for_status()
                if results := found.json().get("results"):
                    contact_id = results[0]["id"]
                    break
        if contact_id:
            http.patch(f"{HUBSPOT}/contacts/{contact_id}", json={"properties": props}).raise_for_status()
        else:
            created = http.post(f"{HUBSPOT}/contacts", json={"properties": props})
            created.raise_for_status()
            contact_id = created.json()["id"]
        note = http.post(f"{HUBSPOT}/notes", json={
            "properties": {"hs_timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "hs_note_body": html.escape(brief["text"]).replace("\n", "<br>")},
            "associations": [{"to": {"id": contact_id},
                              "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": NOTE_TO_CONTACT}]}],
        })
        note.raise_for_status()
    return True


def next_call_slot(tz_name: str, now: datetime | None = None) -> tuple[datetime, datetime]:
    """A 20-minute hold at 10:00 on the next working day, in the house's own time zone."""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Europe/London")
    local = (now or datetime.now(tz)).astimezone(tz)
    day = local.date() + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    start = datetime.combine(day, dtime(10, 0), tzinfo=tz)
    return start, start + timedelta(minutes=20)


def hold_calendar(house: dict, guest: dict, brief: dict) -> bool:
    token = oauth.access_token(house["id"], "google")
    if not token:
        return False
    start, end = next_call_slot(house.get("timezone") or "Europe/London")
    r = httpx.post(GCAL, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT, json={
        "summary": f"Call {brief['title']}",
        "description": brief["text"],
        "start": {"dateTime": start.isoformat(), "timeZone": str(start.tzinfo)},
        "end": {"dateTime": end.isoformat(), "timeZone": str(end.tzinfo)},
        "reminders": {"useDefault": True},
    })
    r.raise_for_status()
    return True


def email_house(house: dict, guest: dict, brief: dict) -> bool:
    if not house.get("notify_email"):
        return False
    from ..provisioning import send_email  # local import: provisioning pulls in the voice stack

    rows = "".join(f"<tr><td style='color:#7a7264;padding:4px 16px 4px 0'>{html.escape(k)}</td>"
                   f"<td style='padding:4px 0'>{html.escape(v)}</td></tr>" for k, v in brief["lines"])
    lead = f"<p>{html.escape(brief['summary'])}</p>" if brief.get("summary") else ""
    body = (f"<div style='font-family:Georgia,serif;color:#1b1a17'><p style='letter-spacing:.2em;font-size:12px;color:#9a7b4f'>"
            f"{html.escape(house['name'].upper())} · NEW REQUEST FOR A BROKER</p>{lead}<table>{rows}</table></div>")
    send_email(house["notify_email"], f"For a broker: {brief['title']}", body)
    return True
