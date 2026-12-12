"""Registering a house's own WhatsApp number through Twilio.

Meta allows one WhatsApp Business Account per Twilio account, so each house gets its own Twilio subaccount.
The house completes Meta's Embedded Signup in our portal (which yields their WABA id); we then register
their number as a sender on their subaccount with the Senders API and point its webhook at us.
"""
import httpx

from ..config import get_settings

API = "https://api.twilio.com/2010-04-01"
SENDERS = "https://messaging.twilio.com/v2/Channels/Senders"
TIMEOUT = 20


class NotConfigured(RuntimeError):
    pass


def _main_auth() -> tuple[str, str]:
    s = get_settings()
    if not (s.twilio_account_sid and s.twilio_auth_token):
        raise NotConfigured("TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN are required to connect WhatsApp")
    return s.twilio_account_sid, s.twilio_auth_token


def create_subaccount(friendly_name: str) -> tuple[str, str]:
    r = httpx.post(f"{API}/Accounts.json", data={"FriendlyName": friendly_name[:64]}, auth=_main_auth(), timeout=TIMEOUT)
    r.raise_for_status()
    body = r.json()
    return body["sid"], body["auth_token"]


def create_sender(sub_sid: str, sub_token: str, number: str, waba_id: str, display_name: str) -> dict:
    callback = f"{get_settings().public_base_url}/whatsapp/webhook"
    r = httpx.post(
        SENDERS,
        json={
            "sender_id": f"whatsapp:{number}",
            "configuration": {"waba_id": waba_id},
            "profile": {"name": display_name},
            "webhook": {"callback_url": callback, "callback_method": "POST"},
        },
        auth=(sub_sid, sub_token),
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def fetch_sender(sub_sid: str, sub_token: str, sender_sid: str) -> dict:
    r = httpx.get(f"{SENDERS}/{sender_sid}", auth=(sub_sid, sub_token), timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def status_label(twilio_status: str | None) -> str:
    """Twilio's sender states, folded into what a house needs to know."""
    s = (twilio_status or "").upper()
    if s == "ONLINE":
        return "live"
    if s in ("CREATING", "PENDING_VERIFICATION", "VERIFYING", "TWILIO_REVIEW", "ONLINE:UPDATING"):
        return "pending"
    if s in ("OFFLINE", "DRAFT", "STUBBED"):
        return "offline"
    return "failed" if s else "not_connected"
