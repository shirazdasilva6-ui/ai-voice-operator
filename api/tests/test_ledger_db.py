"""Concierge tools and the staff ledger against real Postgres."""
import uuid

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import db as appdb
from app import houses, ledger
from app.concierge import handover
from app.concierge.tools import run_tool
from app.config import get_settings


@pytest.fixture
def house(db):
    h, _ = houses.create(f"Maison {uuid.uuid4().hex[:6]}", slug=f"t-{uuid.uuid4().hex[:10]}", min_budget_eur=20000)
    return h


@pytest.fixture
def guest(house):
    return ledger.guest_key(house["id"], "web", uuid.uuid4())


@pytest.fixture
def handovers(monkeypatch):
    calls = []
    monkeypatch.setattr(handover, "dispatch_in_background", lambda h, cid, s: calls.append((h["id"], cid, s)))
    return calls


def test_enquiry_builds_up_across_turns_and_qualifies(house, guest):
    r1 = run_tool("record_enquiry", {"sector": "yacht", "destination": "Amalfi coast"}, guest, house)
    assert r1 == {"status": "needs_info", "missing": ["dates", "guests", "budget_eur"]}

    # A later turn only mentions the new details; earlier ones must be kept.
    r2 = run_tool("record_enquiry", {"dates": "late July", "guests": 8, "budget_eur": 120_000}, guest, house)
    assert r2 == {"status": "qualified", "missing": []}

    client = ledger.upsert_client(guest, house["id"])
    e = ledger.get_enquiry(client["id"])
    assert (e["destination"], e["sector"], e["guests"], e["status"]) == ("Amalfi coast", "yacht", 8, "qualified")
    assert e["score"] >= 80


def test_each_house_sets_its_own_budget_floor(db, guest, house):
    strict = houses.update(house["id"], min_budget_eur=200_000)
    assert run_tool("record_enquiry", {"budget_eur": 150_000}, guest, strict)["status"] == "below_minimum"


def test_hand_over_refused_until_qualified_then_dispatched_once(house, guest, handovers):
    assert run_tool("hand_to_broker", {"summary": "x"}, guest, house)["ok"] is False
    run_tool("record_enquiry", {"destination": "Courchevel", "dates": "New Year", "guests": 6, "budget_eur": 90_000}, guest, house)
    assert run_tool("hand_to_broker", {"summary": "Chalet, New Year, six guests"}, guest, house)["ok"] is True
    assert run_tool("hand_to_broker", {"summary": "again"}, guest, house)["ok"] is True
    assert len(handovers) == 1  # the broker's CRM, calendar and inbox hear about it once
    # A detail changing afterwards must not pull the guest back from the broker.
    assert run_tool("record_enquiry", {"guests": 7}, guest, house)["status"] == "handed_over"


def test_preferences_are_kept_once(house, guest):
    assert run_tool("save_preference", {"text": "Prefers a stern cabin"}, guest, house)["saved"] is True
    assert run_tool("save_preference", {"text": "prefers a STERN cabin"}, guest, house)["already_known"] is True
    detail = ledger.get_client(str(ledger.upsert_client(guest, house["id"])["id"]))
    assert [p["text"] for p in detail["preferences"]] == ["Prefers a stern cabin"]


def test_model_cannot_set_tier_or_staff_notes(house, guest):
    run_tool("save_guest_details", {"name": "Mr Okafor", "home_city": "London", "tier": "vip", "notes": "x"}, guest, house)
    c = ledger.upsert_client(guest, house["id"])
    assert (c["name"], c["home_city"], c["tier"], c["notes"]) == ("Mr Okafor", "London", "new", None)


def test_unknown_tool_is_refused(house, guest):
    assert "error" in run_tool("delete_everything", {}, guest, house)


# ---- staff API ----

@pytest.fixture
def api(db, monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "dash-test")
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    from app.main import app

    yield TestClient(app)
    get_settings.cache_clear()


ADMIN = {"Authorization": "Bearer dash-test"}


def make_house(api) -> tuple[dict, dict]:
    r = api.post("/houses", json={"name": "Maison", "slug": f"m-{uuid.uuid4().hex[:10]}"}, headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert 'data-house="' in body["snippet"]
    return body["house"], {"Authorization": f"Bearer {body['staff_access_key']}"}


def test_a_house_sees_only_its_own_guests(api):
    a, a_key = make_house(api)
    b, b_key = make_house(api)
    ga = ledger.upsert_client(ledger.guest_key(a["id"], "web", uuid.uuid4()), a["id"], name="Guest of A")
    gb = ledger.upsert_client(ledger.guest_key(b["id"], "web", uuid.uuid4()), b["id"], name="Guest of B")

    a_ids = {r["id"] for r in api.get("/ledger/clients", headers=a_key).json()}
    assert str(ga["id"]) in a_ids and str(gb["id"]) not in a_ids
    # Reading, editing or annotating another house's guest looks exactly like a missing guest.
    assert api.get(f"/ledger/clients/{gb['id']}", headers=a_key).status_code == 404
    assert api.post(f"/ledger/clients/{gb['id']}", json={"notes": "x"}, headers=a_key).status_code == 404
    assert api.post(f"/ledger/clients/{gb['id']}/preferences", json={"text": "x"}, headers=a_key).status_code == 404
    assert ledger.get_client_row(str(gb["id"]))["notes"] is None
    # The firm's admin sees both.
    admin_ids = {r["id"] for r in api.get("/ledger/clients?limit=500", headers=ADMIN).json()}
    assert {str(ga["id"]), str(gb["id"])} <= admin_ids


def test_staff_cannot_reach_admin_endpoints(api):
    _, key = make_house(api)
    assert api.get("/houses", headers=key).status_code == 403
    assert api.post("/houses", json={"name": "Mine now"}, headers=key).status_code == 403


def test_staff_manage_their_own_settings_and_rotated_keys_stop_working(api):
    h, key = make_house(api)
    me = api.get("/houses/me", headers=key).json()
    assert me["id"] == h["id"] and "staff_token_hash" not in me and "twilio_subaccount_token_enc" not in me
    r = api.post("/houses/me", json={"accent": "#9a7b4f", "allowed_origins": ["https://maison.example"],
                                     "notify_email": "brokers@maison.example", "timezone": "Europe/Monaco"}, headers=key)
    assert r.status_code == 200 and r.json()["accent"] == "#9a7b4f"
    new = api.post(f"/houses/{h['id']}/rotate-key", headers=ADMIN).json()["staff_access_key"]
    assert api.get("/houses/me", headers=key).status_code == 401
    assert api.get("/houses/me", headers={"Authorization": f"Bearer {new}"}).status_code == 200


def test_staff_can_search_read_and_annotate_a_client(api):
    h, key = make_house(api)
    house = houses.get(h["id"])
    guest = ledger.guest_key(h["id"], "web", uuid.uuid4())
    tag = uuid.uuid4().hex[:8]
    run_tool("save_guest_details", {"name": f"Guest {tag}", "home_city": "Geneva"}, guest, house)
    run_tool("save_preference", {"text": f"Krug {tag} on arrival"}, guest, house)
    appdb.append_message(guest, "user", "We would like a villa in Antibes.")
    cid = str(ledger.upsert_client(guest, h["id"])["id"])

    found = api.get(f"/ledger/clients?q=Krug {tag}", headers=key).json()
    assert [r["id"] for r in found] == [cid]

    r = api.post(f"/ledger/clients/{cid}", json={"tier": "vip", "broker": "A. Moreau", "notes": "Calls after 6pm"}, headers=key)
    assert r.status_code == 200 and r.json()["tier"] == "vip"
    assert api.post(f"/ledger/clients/{cid}/preferences", json={"text": "No helicopter transfers"}, headers=key).json() == {"added": True}

    detail = api.get(f"/ledger/clients/{cid}", headers=key).json()
    assert detail["broker"] == "A. Moreau"
    assert {p["source"] for p in detail["preferences"]} == {"concierge", "staff"}
    assert detail["conversation"][0] == {"role": "user", "text": "We would like a villa in Antibes."}


def test_unknown_client_is_404(api):
    assert api.get(f"/ledger/clients/{uuid.uuid4()}", headers=ADMIN).status_code == 404
    assert api.get("/ledger/clients/not-a-uuid", headers=ADMIN).status_code == 404


# ---- connections ----

def test_oauth_callback_stores_tokens_encrypted_for_the_right_house(api, monkeypatch):
    from app.integrations import oauth

    h, key = make_house(api)
    monkeypatch.setenv("HUBSPOT_CLIENT_ID", "cid")
    monkeypatch.setenv("HUBSPOT_CLIENT_SECRET", "sec")
    get_settings.cache_clear()
    url = api.post("/houses/me/connections/hubspot/start", headers=key).json()["url"]
    state = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))["state"]

    monkeypatch.setattr(oauth, "_token_request", lambda p, d: {"access_token": "at-secret", "refresh_token": "rt-secret", "expires_in": 1800})
    monkeypatch.setattr(oauth, "_account_label", lambda p, t: "maison.hubspot.com")
    r = api.get(f"/oauth/hubspot/callback?code=abc&state={state}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/settings?connected=hubspot")

    with appdb.conn() as c:
        raw = c.execute("select * from house_connections where house_id = %s", (h["id"],)).fetchone()
    assert "at-secret" not in raw["access_token_enc"] and "rt-secret" not in raw["refresh_token_enc"]
    assert oauth.access_token(h["id"], "hubspot") == "at-secret"
    assert [c["provider"] for c in api.get("/houses/me", headers=key).json()["connections"]] == ["hubspot"]

    # A forged or reused-elsewhere state never stores anything.
    r = api.get("/oauth/google/callback?code=abc&state=" + state, follow_redirects=False)
    assert r.headers["location"].endswith("/settings?error=google")
    assert api.post("/houses/me/connections/hubspot/disconnect", headers=key).json() == {"disconnected": True}


def test_whatsapp_connect_then_inbound_messages_reach_that_house(api, monkeypatch):
    from twilio.request_validator import RequestValidator

    from app.concierge import chat as concierge_chat
    from app.integrations import whatsapp_senders

    h, key = make_house(api)
    number = "+3779" + str(uuid.uuid4().int)[:7]
    subs = []
    monkeypatch.setattr(whatsapp_senders, "create_subaccount", lambda name: subs.append(name) or ("ACsub" + h["id"][:8], "sub-token"))
    monkeypatch.setattr(whatsapp_senders, "create_sender", lambda sid, tok, num, waba, name: {"sid": "XE123", "status": "CREATING"})
    body = {"phone_number": number, "waba_id": "123456789", "display_name": "Maison"}
    r = api.post("/houses/me/whatsapp", json=body, headers=key)
    assert r.status_code == 200 and r.json()["whatsapp_status"] == "pending" and r.json()["whatsapp_number"] == number
    api.post("/houses/me/whatsapp", json=body, headers=key)
    assert len(subs) == 1  # a retry reuses the subaccount
    assert "sub-token" not in (houses.get(h["id"])["twilio_subaccount_token_enc"] or "")

    # Another house cannot claim the same number.
    _, other = make_house(api)
    assert api.post("/houses/me/whatsapp", json=body, headers=other).status_code == 409

    seen = []
    monkeypatch.setattr(concierge_chat, "reply", lambda house, gk, text: seen.append((house["id"], gk, text)) or "Certainly.")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "main-token")
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:8000")
    get_settings.cache_clear()
    form = {"From": "whatsapp:+447700900123", "To": f"whatsapp:{number}", "Body": "A villa for August"}
    url = "http://localhost:8000/whatsapp/webhook"
    signed_by_sub = {"X-Twilio-Signature": RequestValidator("sub-token").compute_signature(url, form)}
    signed_by_main = {"X-Twilio-Signature": RequestValidator("main-token").compute_signature(url, form)}
    assert api.post("/whatsapp/webhook", data=form, headers=signed_by_main).status_code == 403
    r = api.post("/whatsapp/webhook", data=form, headers=signed_by_sub)
    assert r.status_code == 200 and "Certainly." in r.text
    assert seen == [(uuid.UUID(h["id"]), f"{h['id']}:wa:+447700900123", "A villa for August")]


def test_hand_over_pushes_to_hubspot_and_emails_the_house(api, monkeypatch):
    import httpx

    from app.integrations import oauth

    h, _ = make_house(api)
    house = houses.update(h["id"], notify_email="brokers@maison.example")
    guest = ledger.guest_key(h["id"], "web", uuid.uuid4())
    run_tool("save_guest_details", {"name": "Isabelle Laurent", "email": f"{uuid.uuid4().hex[:6]}@example.com"}, guest, house)
    monkeypatch.setattr(handover, "dispatch_in_background", lambda *a: None)
    run_tool("record_enquiry", {"destination": "Amalfi", "dates": "July", "guests": 8, "budget_eur": 150_000}, guest, house)
    run_tool("hand_to_broker", {"summary": "Eight guests, July."}, guest, house)
    cid = ledger.upsert_client(guest, h["id"])["id"]

    requests = []

    def hubspot(req: httpx.Request):
        requests.append((req.method, req.url.path, req.headers["authorization"]))
        if req.url.path.endswith("/search"):
            return httpx.Response(200, json={"results": []})
        return httpx.Response(201, json={"id": "501"})

    real_client = httpx.Client
    monkeypatch.setattr(handover.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(hubspot), **kw))
    monkeypatch.setattr(oauth, "access_token", lambda hid, p: "hs-token" if p == "hubspot" else None)
    emails = []
    import app.provisioning as provisioning

    monkeypatch.setattr(provisioning, "send_email", lambda to, subject, body: emails.append((to, subject, body)))

    done = handover.dispatch(h["id"], cid, "Eight guests, July.")
    assert done == {"hubspot": True, "calendar": False, "email": True}
    assert [(m, p) for m, p, _ in requests] == [("POST", "/crm/v3/objects/contacts/search"),
                                                 ("POST", "/crm/v3/objects/contacts"), ("POST", "/crm/v3/objects/notes")]
    assert all(a == "Bearer hs-token" for _, _, a in requests)
    assert emails[0][0] == "brokers@maison.example" and "Isabelle Laurent: Amalfi" in emails[0][1]
    assert ledger.get_enquiry(cid)["broker_synced_at"] is not None
