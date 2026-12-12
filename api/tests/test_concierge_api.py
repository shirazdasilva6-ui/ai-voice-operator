"""The concierge is public and the ledger is private. None of these checks need the database."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import ledger as ledger_mod
from app.concierge import chat as concierge_chat
from app.config import get_settings
from app.routes import concierge as concierge_route

HOUSE = {"id": uuid.UUID("11111111-1111-1111-1111-111111111111"), "name": "Maison Test", "accent": "#123456",
         "greeting": None, "widget_key": "pk_testtesttest", "allowed_origins": ["https://maison.example"],
         "min_budget_eur": 20000}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "dash-test")
    monkeypatch.setenv("CONCIERGE_RATE_PER_MINUTE", "2")
    get_settings.cache_clear()
    concierge_route.limiter.reset()
    seen = []
    monkeypatch.setattr(concierge_chat, "reply", lambda house, key, text: seen.append((house["name"], key, text)) or "Certainly.")
    monkeypatch.setattr(concierge_route.houses, "by_widget_key", lambda k: HOUSE if k == HOUSE["widget_key"] else None)
    from app.main import app

    yield TestClient(app), seen  # no `with`: skips lifespan, so no DB pool is opened
    get_settings.cache_clear()
    concierge_route.limiter.reset()


ALLOWED = {"Origin": "https://maison.example"}


def test_session_gives_a_fresh_id_with_the_house_greeting_and_brand(client):
    c, _ = client
    a = c.post("/concierge/session", json={"house": HOUSE["widget_key"]}, headers=ALLOWED).json()
    b = c.post("/concierge/session", json={"house": HOUSE["widget_key"]}, headers=ALLOWED).json()
    assert a["session_id"] != b["session_id"]
    uuid.UUID(a["session_id"])
    assert "Maison Test" in a["message"]
    assert a["house"] == {"name": "Maison Test", "accent": "#123456"}


def test_unknown_house_is_404(client):
    c, _ = client
    assert c.post("/concierge/session", json={"house": "pk_nobodyhere"}).status_code == 404


def test_a_website_not_on_the_house_list_is_refused(client):
    c, seen = client
    r = c.post("/concierge/chat", json={"house": HOUSE["widget_key"], "session_id": str(uuid.uuid4()), "message": "hi"},
               headers={"Origin": "https://copycat.example"})
    assert r.status_code == 403
    assert seen == []


def test_chat_scopes_the_guest_to_the_house_and_web_key_space(client):
    c, seen = client
    sid = str(uuid.uuid4())
    r = c.post("/concierge/chat", json={"house": HOUSE["widget_key"], "session_id": sid, "message": "A yacht in July"}, headers=ALLOWED)
    assert r.status_code == 200 and r.json() == {"message": "Certainly."}
    assert seen == [("Maison Test", f"{HOUSE['id']}:web:{sid}", "A yacht in July")]


def test_chat_rejects_a_malformed_session(client):
    c, seen = client
    r = c.post("/concierge/chat", json={"house": HOUSE["widget_key"], "session_id": "x" * 36, "message": "hello"})
    assert r.status_code == 422
    assert seen == []


def test_chat_rejects_an_oversized_message(client):
    c, seen = client
    r = c.post("/concierge/chat", json={"house": HOUSE["widget_key"], "session_id": str(uuid.uuid4()), "message": "a" * 5000})
    assert r.status_code == 422
    assert seen == []


def test_chat_is_rate_limited_per_session(client):
    c, seen = client
    body = {"house": HOUSE["widget_key"], "session_id": str(uuid.uuid4()), "message": "hi"}
    codes = [c.post("/concierge/chat", json=body, headers=ALLOWED).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert len(seen) == 2


def test_concierge_can_be_switched_off(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("CONCIERGE_PUBLIC", "false")
    get_settings.cache_clear()
    assert c.post("/concierge/session", json={"house": HOUSE["widget_key"]}).status_code == 404
    assert c.get("/widget.js").status_code == 404


def test_widget_script_is_served_with_cors_for_any_site(client):
    c, _ = client
    r = c.get("/widget.js", headers={"Origin": "https://maison.example"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/javascript")
    assert "data-house" in r.text


def test_public_paths_answer_preflight_from_a_house_website(client):
    c, _ = client
    r = c.options("/concierge/chat", headers={"Origin": "https://maison.example", "Access-Control-Request-Method": "POST",
                                              "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 204
    assert r.headers["access-control-allow-origin"] == "https://maison.example"
    assert "access-control-allow-credentials" not in r.headers  # never cookies on the public paths


def test_private_paths_do_not_reflect_foreign_origins(client):
    c, _ = client
    r = c.get("/ledger/clients", headers={"Origin": "https://maison.example"})
    assert r.headers.get("access-control-allow-origin") != "https://maison.example"


@pytest.mark.parametrize("path", ["/ledger/clients", f"/ledger/clients/{uuid.uuid4()}", "/houses/me", "/houses"])
def test_staff_paths_reject_missing_or_wrong_keys_without_a_db_lookup(client, path):
    c, _ = client
    assert c.get(path).status_code == 401
    assert c.get(path, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_ledger_update_rejects_unknown_tier(client):
    c, _ = client
    r = c.post(f"/ledger/clients/{uuid.uuid4()}", json={"tier": "platinum"}, headers={"Authorization": "Bearer dash-test"})
    assert r.status_code == 422


def test_admin_must_name_a_house_for_house_settings(client):
    c, _ = client
    assert c.get("/houses/me", headers={"Authorization": "Bearer dash-test"}).status_code == 400
    assert c.get("/houses/me", headers={"Authorization": "Bearer dash-test", "X-House-Id": "nope"}).status_code == 404


def test_ledger_rejects_unknown_columns_before_sql():
    with pytest.raises(ValueError):
        ledger_mod.upsert_client("k", HOUSE["id"], **{"tier; drop table clients": "x"})
    with pytest.raises(ValueError):
        ledger_mod.upsert_enquiry("00000000-0000-0000-0000-000000000000", **{"status = 'x'--": "x"})


def test_rate_limiter_window_resets():
    import time

    rl = concierge_route.RateLimiter()
    assert rl.allow("k", 1, window_s=0.05)
    assert not rl.allow("k", 1, window_s=0.05)
    time.sleep(0.06)
    assert rl.allow("k", 1, window_s=0.05)
