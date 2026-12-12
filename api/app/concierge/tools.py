"""Tools the concierge model may call. Each one writes to the client ledger."""
import logging
import time

from .. import db, ledger
from . import handover
from .enquiry import EnquirySignals, decide, score

log = logging.getLogger(__name__)

SECTORS = ["yacht", "jet", "villa", "property", "motor", "other"]

TOOLS = [
    {
        "name": "record_enquiry",
        "description": "Save everything known so far about the guest's request. Returns the status to follow and what is still missing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sector": {"type": "string", "enum": SECTORS},
                "destination": {"type": "string", "description": "Where, in the guest's words, e.g. 'Amalfi coast'"},
                "dates": {"type": "string", "description": "When, in the guest's words, e.g. 'second half of July'"},
                "guests": {"type": "integer", "description": "Number of people travelling"},
                "budget_eur": {"type": "integer", "description": "Budget in EUR (per week for stays and charters, per trip for flights)"},
                "wishes": {"type": "string", "description": "Anything special they asked for"},
            },
        },
    },
    {
        "name": "save_guest_details",
        "description": "Save the guest's own details when they share them.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "email": {"type": "string"},
                "phone": {"type": "string"},
                "home_city": {"type": "string"},
                "languages": {"type": "string"},
                "party": {"type": "string", "description": "Who usually travels with them"},
            },
        },
    },
    {
        "name": "save_preference",
        "description": "Remember one lasting taste or habit of the guest, in a short phrase.",
        "input_schema": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "e.g. 'Prefers a stern cabin', 'Vegetarian', 'Travels with a small dog'"}},
            "required": ["text"],
        },
    },
    {
        "name": "hand_to_broker",
        "description": "Pass a qualified enquiry to a broker. Only call once record_enquiry has returned 'qualified'.",
        "input_schema": {
            "type": "object",
            "properties": {"summary": {"type": "string", "description": "Two lines a broker can act on"}},
            "required": ["summary"],
        },
    },
]


def _str(v, limit: int = 300) -> str | None:
    if v is None:
        return None
    v = str(v).strip()
    return v[:limit] or None


def _int(v) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n < 2_000_000_000 else None


def _record_enquiry(house: dict, client: dict, args: dict) -> dict:
    current = ledger.get_enquiry(client["id"]) or {}
    merged = {
        "sector": args.get("sector") if args.get("sector") in SECTORS else current.get("sector"),
        "destination": _str(args.get("destination")) or current.get("destination"),
        "dates": _str(args.get("dates"), 120) or current.get("dates"),
        "guests": _int(args.get("guests")) if args.get("guests") is not None else current.get("guests"),
        "budget_eur": _int(args.get("budget_eur")) if args.get("budget_eur") is not None else current.get("budget_eur"),
        "wishes": _str(args.get("wishes"), 1000) or current.get("wishes"),
    }
    signals = EnquirySignals(**{k: merged[k] for k in ("destination", "dates", "guests", "budget_eur", "wishes")})
    floor = house["min_budget_eur"]
    status = decide(signals, floor)
    if current.get("status") == "handed_over" and status == "qualified":
        status = "handed_over"  # already with a broker; a detail changing doesn't pull it back
    ledger.upsert_enquiry(client["id"], **merged, score=score(signals, floor), status=status)
    return {"status": status, "missing": signals.missing()}


def _save_guest_details(house: dict, client: dict, args: dict) -> dict:
    fields = {k: _str(args.get(k), 200) for k in ledger.CONCIERGE_CLIENT_COLUMNS}
    ledger.upsert_client(client["guest_key"], client["house_id"], **fields)
    return {"saved": sorted(k for k, v in fields.items() if v)}


def _save_preference(house: dict, client: dict, args: dict) -> dict:
    added = ledger.add_preference(client["id"], _str(args.get("text")) or "", source="concierge")
    return {"saved": added, "already_known": not added}


def _hand_to_broker(house: dict, client: dict, args: dict) -> dict:
    enquiry = ledger.get_enquiry(client["id"])
    if not enquiry or enquiry["status"] not in ("qualified", "handed_over"):
        return {"ok": False, "reason": "Enquiry is not qualified yet. Call record_enquiry first."}
    note = _str(args.get("summary"), 600)
    first_time = enquiry["status"] != "handed_over"
    ledger.upsert_enquiry(client["id"], status="handed_over", wishes=enquiry.get("wishes") or note)
    log.info("concierge hand-over for client %s", client["id"])
    if first_time:
        # CRM, calendar and email run after the reply, so the guest never waits on a third party.
        handover.dispatch_in_background(house, client["id"], note)
    return {"ok": True, "message": "A broker will be in touch personally."}


HANDLERS = {
    "record_enquiry": _record_enquiry,
    "save_guest_details": _save_guest_details,
    "save_preference": _save_preference,
    "hand_to_broker": _hand_to_broker,
}


def run_tool(name: str, args: dict, guest_key: str, house: dict) -> dict:
    start = time.perf_counter()
    ok = True
    try:
        handler = HANDLERS.get(name)
        if not handler:
            ok = False
            return {"error": f"unknown tool {name}"}
        client = ledger.upsert_client(guest_key, house["id"])
        return handler(house, client, args or {})
    except Exception:
        ok = False
        log.exception("concierge tool %s failed", name)
        return {"error": "That could not be saved just now. Continue the conversation; a broker will follow up."}
    finally:
        db.log_tool_event("concierge", name, int((time.perf_counter() - start) * 1000), ok)
