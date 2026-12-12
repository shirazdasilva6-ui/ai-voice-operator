"""The concierge is public and the ledger is private. Neither needs the database for these checks."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import ledger as ledger_mod
from app.concierge import chat as concierge_chat
from app.config import get_settings
from app.routes import concierge as concierge_route


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DASHBOARD_TOKEN", "dash-test")
    monkeypatch.setenv("CONCIERGE_RATE_PER_MINUTE", "2")
    get_settings.cache_clear()
    concierge_route.limiter.reset()
    seen = []
    monkeypatch.setattr(concierge_chat, "reply", lambda key, text: seen.append((key, text)) or "Certainly.")
    from app.main import app

    yield TestClient(app), seen  # no `with`: skips lifespan, so no DB pool is opened
    get_settings.cache_clear()
    concierge_route.limiter.reset()


def test_session_gives_a_fresh_id_and_the_house_greeting(client):
    c, _ = client
    a, b = c.post("/concierge/session").json(), c.post("/concierge/session").json()
    assert a["session_id"] != b["session_id"]
    uuid.UUID(a["session_id"])
    assert "Haygon" in a["message"]


def test_chat_scopes_the_guest_to_the_web_key_space(client):
    c, seen = client
    sid = str(uuid.uuid4())
    r = c.post("/concierge/chat", json={"session_id": sid, "message": "A yacht in July"})
    assert r.status_code == 200 and r.json() == {"message": "Certainly."}
    assert seen == [(f"web:{sid}", "A yacht in July")]


def test_chat_rejects_a_malformed_session(client):
    c, seen = client
    r = c.post("/concierge/chat", json={"session_id": "x" * 36, "message": "hello"})
    assert r.status_code == 422
    assert seen == []


def test_chat_rejects_an_oversized_message(client):
    c, seen = client
    r = c.post("/concierge/chat", json={"session_id": str(uuid.uuid4()), "message": "a" * 5000})
    assert r.status_code == 422
    assert seen == []


def test_chat_is_rate_limited_per_session(client):
    c, seen = client
    sid = str(uuid.uuid4())
    codes = [c.post("/concierge/chat", json={"session_id": sid, "message": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert len(seen) == 2


def test_concierge_can_be_switched_off(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("CONCIERGE_PUBLIC", "false")
    get_settings.cache_clear()
    assert c.post("/concierge/session").status_code == 404


@pytest.mark.parametrize("path", ["/ledger/clients", f"/ledger/clients/{uuid.uuid4()}"])
def test_ledger_rejects_missing_or_wrong_token(client, path):
    c, _ = client
    assert c.get(path).status_code == 401
    assert c.get(path, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_ledger_update_rejects_unknown_tier(client):
    c, _ = client
    r = c.post(f"/ledger/clients/{uuid.uuid4()}", json={"tier": "platinum"}, headers={"Authorization": "Bearer dash-test"})
    assert r.status_code == 422


def test_ledger_rejects_unknown_columns_before_sql():
    with pytest.raises(ValueError):
        ledger_mod.upsert_client("web:x", **{"tier; drop table clients": "x"})
    with pytest.raises(ValueError):
        ledger_mod.upsert_enquiry("00000000-0000-0000-0000-000000000000", **{"status = 'x'--": "x"})


def test_rate_limiter_window_resets():
    rl = concierge_route.RateLimiter()
    assert rl.allow("k", 1, window_s=0.05)
    assert not rl.allow("k", 1, window_s=0.05)
    import time

    time.sleep(0.06)
    assert rl.allow("k", 1, window_s=0.05)
