"""Pure checks for the connection plumbing: state signing, encryption, scheduling, validation. No database."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app import crypto, houses
from app.concierge.handover import briefing, next_call_slot
from app.config import get_settings
from app.integrations import oauth, whatsapp_senders
from app.routes.houses import NewHouse, Settings, WhatsAppIn


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_tokens_are_encrypted_at_rest_and_round_trip():
    secret = "pat-na1-abc123"
    stored = crypto.encrypt(secret)
    assert secret not in stored
    assert crypto.decrypt(stored) == secret
    assert crypto.encrypt(None) is None


def test_a_changed_key_is_reported_not_silently_wrong(monkeypatch):
    stored = crypto.encrypt("x")
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    with pytest.raises(crypto.NotConfigured):
        crypto.decrypt(stored)


def test_staff_keys_are_random_and_only_hashes_compare():
    a, b = crypto.new_staff_token(), crypto.new_staff_token()
    assert a != b and a.startswith("hg_") and len(a) > 40
    assert crypto.hash_token(a) != a and crypto.hash_token(a) == crypto.hash_token(a)


def test_oauth_state_round_trips_to_the_house():
    state = oauth.sign_state("house-123", "hubspot")
    assert oauth.verify_state(state, "hubspot") == "house-123"


@pytest.mark.parametrize("mutate", [
    lambda s: s[:-2] + ("aa" if not s.endswith("aa") else "bb"),          # forged signature
    lambda s: "eyJoIjoib3RoZXItaG91c2UifQ" + s[s.index("."):],             # swapped house
    lambda s: s.replace(".", ""),                                           # malformed
])
def test_tampered_oauth_state_is_refused(mutate):
    with pytest.raises(oauth.OAuthError):
        oauth.verify_state(mutate(oauth.sign_state("house-123", "google")), "google")


def test_oauth_state_for_one_provider_cannot_be_used_for_another():
    with pytest.raises(oauth.OAuthError):
        oauth.verify_state(oauth.sign_state("h", "hubspot"), "google")


def test_oauth_state_expires():
    state = oauth.sign_state("h", "google", now=1_000)
    with pytest.raises(oauth.OAuthError):
        oauth.verify_state(state, "google", now=1_000 + oauth.STATE_TTL_S + 1)


def test_authorize_url_needs_client_credentials(monkeypatch):
    with pytest.raises(oauth.OAuthError):
        oauth.authorize_url("hubspot", "h")
    monkeypatch.setenv("HUBSPOT_CLIENT_ID", "cid")
    monkeypatch.setenv("HUBSPOT_CLIENT_SECRET", "sec")
    get_settings.cache_clear()
    url = oauth.authorize_url("hubspot", "h")
    assert url.startswith("https://app.hubspot.com/oauth/authorize?") and "client_id=cid" in url and "sec" not in url


def test_google_asks_for_offline_access_so_holds_keep_working(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "g")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "s")
    get_settings.cache_clear()
    url = oauth.authorize_url("google", "h")
    assert "access_type=offline" in url and "calendar.events" in url


def test_calendar_hold_skips_the_weekend_and_uses_the_house_time_zone():
    friday_evening = datetime(2027, 1, 8, 19, 0, tzinfo=ZoneInfo("Europe/Monaco"))
    start, end = next_call_slot("Europe/Monaco", now=friday_evening)
    assert start.weekday() == 0 and (start.hour, start.minute) == (10, 0)
    assert str(start.tzinfo) == "Europe/Monaco"
    assert (end - start).total_seconds() == 20 * 60


def test_unknown_time_zone_falls_back_safely():
    start, _ = next_call_slot("Mars/Olympus")
    assert str(start.tzinfo) == "Europe/London"


def test_briefing_carries_the_request_and_preferences():
    guest = {"name": "Mrs Laurent", "email": "l@example.com", "notes": "staff only",
             "enquiry": {"destination": "Amalfi", "dates": "July", "guests": 8, "budget_eur": 150000},
             "preferences": [{"text": "Stern cabin"}]}
    b = briefing(guest, "Eight guests, July, Amalfi.")
    assert b["title"] == "Mrs Laurent: Amalfi"
    assert "Budget (EUR): 150,000" in b["text"] and "Stern cabin" in b["text"]
    assert "staff only" not in b["text"]


@pytest.mark.parametrize("raw,label", [("ONLINE", "live"), ("CREATING", "pending"), ("PENDING_VERIFICATION", "pending"),
                                       ("OFFLINE", "offline"), ("TWILIO_REJECTED", "failed"), (None, "not_connected")])
def test_whatsapp_status_is_folded_for_the_house(raw, label):
    assert whatsapp_senders.status_label(raw) == label


def test_house_settings_are_validated():
    assert Settings(allowed_origins=["https://www.Maison.example/ "]).allowed_origins == ["https://www.maison.example"]
    for bad in ({"accent": "green"}, {"allowed_origins": ["javascript:alert(1)"]}, {"timezone": "Nowhere/Here"},
                {"notify_email": "not-an-email"}, {"min_budget_eur": -1}):
        with pytest.raises(ValidationError):
            Settings(**bad)
    with pytest.raises(ValidationError):
        NewHouse(name="Maison", slug="Bad Slug!")


def test_whatsapp_number_must_be_international():
    assert WhatsAppIn(phone_number="+377 93 00 12 34", waba_id="123456789", display_name="Maison").phone_number == "+37793001234"
    with pytest.raises(ValidationError):
        WhatsAppIn(phone_number="093 001 234", waba_id="123456789", display_name="Maison")


def test_origin_allowlist():
    h = {"allowed_origins": ["https://maison.example"]}
    assert houses.origin_allowed(h, "https://maison.example/")
    assert not houses.origin_allowed(h, "https://evil.example")
    assert houses.origin_allowed({"allowed_origins": []}, "https://anywhere.example")


def test_house_fields_are_whitelisted_before_sql():
    with pytest.raises(ValueError):
        houses.update("00000000-0000-0000-0000-000000000000", **{"name = 'x'--": "y"})
    with pytest.raises(ValueError):
        houses.create("Maison", staff_token_hash="chosen-by-caller")
