"""Concierge tools against real Postgres: what the model calls must land in the ledger, correctly."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import db as appdb
from app import ledger
from app.concierge.tools import run_tool
from app.config import get_settings


@pytest.fixture
def guest(db):
    return f"web:{uuid.uuid4()}"


def test_enquiry_builds_up_across_turns_and_qualifies(guest):
    r1 = run_tool("record_enquiry", {"sector": "yacht", "destination": "Amalfi coast"}, guest)
    assert r1 == {"status": "needs_info", "missing": ["dates", "guests", "budget_eur"]}

    # A later turn only mentions the new details; earlier ones must be kept.
    r2 = run_tool("record_enquiry", {"dates": "late July", "guests": 8, "budget_eur": 120_000}, guest)
    assert r2 == {"status": "qualified", "missing": []}

    client = ledger.upsert_client(guest)
    e = ledger.get_enquiry(client["id"])
    assert (e["destination"], e["sector"], e["guests"], e["status"]) == ("Amalfi coast", "yacht", 8, "qualified")
    assert e["score"] >= 80


def test_low_budget_is_closed_courteously(guest):
    assert run_tool("record_enquiry", {"budget_eur": 3_000}, guest)["status"] == "below_minimum"


def test_hand_over_refused_until_qualified_then_sticks(guest):
    assert run_tool("hand_to_broker", {"summary": "x"}, guest)["ok"] is False
    run_tool("record_enquiry", {"destination": "Courchevel", "dates": "New Year", "guests": 6, "budget_eur": 90_000}, guest)
    assert run_tool("hand_to_broker", {"summary": "Chalet, New Year, six guests"}, guest)["ok"] is True
    # A detail changing afterwards must not pull the guest back from the broker.
    assert run_tool("record_enquiry", {"guests": 7}, guest)["status"] == "handed_over"


def test_preferences_are_kept_once(guest):
    assert run_tool("save_preference", {"text": "Prefers a stern cabin"}, guest)["saved"] is True
    assert run_tool("save_preference", {"text": "prefers a STERN cabin"}, guest)["already_known"] is True
    detail = ledger.get_client(ledger.upsert_client(guest)["id"])
    assert [p["text"] for p in detail["preferences"]] == ["Prefers a stern cabin"]


def test_model_cannot_set_tier_or_staff_notes(guest):
    run_tool("save_guest_details", {"name": "Mr Okafor", "home_city": "London", "tier": "vip", "notes": "x"}, guest)
    c = ledger.upsert_client(guest)
    assert (c["name"], c["home_city"], c["tier"], c["notes"]) == ("Mr Okafor", "London", "new", None)


def test_unknown_tool_is_refused_and_logged(guest):
    assert "error" in run_tool("delete_everything", {}, guest)


@pytest.fixture
def api(db, monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "dash-test")
    get_settings.cache_clear()
    from app.main import app

    yield TestClient(app)
    get_settings.cache_clear()


AUTH = {"Authorization": "Bearer dash-test"}


def test_staff_can_search_read_and_annotate_a_client(api, guest):
    tag = uuid.uuid4().hex[:8]
    run_tool("save_guest_details", {"name": f"Guest {tag}", "home_city": "Geneva"}, guest)
    run_tool("save_preference", {"text": f"Krug {tag} on arrival"}, guest)
    appdb.append_message(guest, "user", "We would like a villa in Antibes.")
    cid = str(ledger.upsert_client(guest)["id"])

    # Search reaches preferences, not just names.
    found = api.get(f"/ledger/clients?q=Krug {tag}", headers=AUTH).json()
    assert [str(r["id"]) for r in found] == [cid]

    r = api.post(f"/ledger/clients/{cid}", json={"tier": "vip", "broker": "A. Moreau", "notes": "Prefers calls after 6pm"}, headers=AUTH)
    assert r.status_code == 200 and r.json()["tier"] == "vip"
    assert api.post(f"/ledger/clients/{cid}/preferences", json={"text": "No helicopter transfers"}, headers=AUTH).json() == {"added": True}

    detail = api.get(f"/ledger/clients/{cid}", headers=AUTH).json()
    assert detail["broker"] == "A. Moreau"
    assert {p["source"] for p in detail["preferences"]} == {"concierge", "staff"}
    assert detail["conversation"][0] == {"role": "user", "text": "We would like a villa in Antibes."}
    assert [str(r["id"]) for r in api.get("/ledger/clients?tier=vip", headers=AUTH).json()].count(cid) == 1


def test_unknown_client_is_404(api):
    assert api.get(f"/ledger/clients/{uuid.uuid4()}", headers=AUTH).status_code == 404
    assert api.get("/ledger/clients/not-a-uuid", headers=AUTH).status_code == 404
