"""OAuth for the accounts a house connects: HubSpot (CRM) and Google (broker calendar).

State is signed, carries the house and expires, so a callback can't be replayed or pointed at another house.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from .. import houses
from ..config import get_settings

STATE_TTL_S = 600
TIMEOUT = 15


@dataclass(frozen=True)
class Provider:
    name: str
    authorize_url: str
    token_url: str
    scopes: tuple[str, ...]
    extra: tuple[tuple[str, str], ...] = ()

    def creds(self) -> tuple[str, str]:
        s = get_settings()
        return getattr(s, f"{self.name}_client_id"), getattr(s, f"{self.name}_client_secret")

    @property
    def configured(self) -> bool:
        cid, secret = self.creds()
        return bool(cid and secret)


PROVIDERS = {
    "hubspot": Provider(
        "hubspot",
        "https://app.hubspot.com/oauth/authorize",
        "https://api.hubapi.com/oauth/v1/token",
        ("oauth", "crm.objects.contacts.read", "crm.objects.contacts.write"),
    ),
    "google": Provider(
        "google",
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        ("https://www.googleapis.com/auth/calendar.events", "openid", "email"),
        (("access_type", "offline"), ("prompt", "consent"), ("include_granted_scopes", "true")),
    ),
}


class OAuthError(RuntimeError):
    pass


def redirect_uri(provider: str) -> str:
    return f"{get_settings().public_base_url}/oauth/{provider}/callback"


def _key() -> bytes:
    key = get_settings().token_encryption_key
    if not key:
        raise OAuthError("TOKEN_ENCRYPTION_KEY is not set")
    return hashlib.sha256(b"oauth-state:" + key.encode()).digest()


def sign_state(house_id: str, provider: str, now: float | None = None) -> str:
    payload = json.dumps({"h": str(house_id), "p": provider, "e": int((now or time.time()) + STATE_TTL_S),
                          "n": secrets.token_urlsafe(8)}, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(hmac.new(_key(), body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return f"{body}.{sig}"


def verify_state(state: str, provider: str, now: float | None = None) -> str:
    """Returns the house id, or raises."""
    try:
        body, sig = state.split(".", 1)
    except ValueError:
        raise OAuthError("malformed state")
    expected = base64.urlsafe_b64encode(hmac.new(_key(), body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    if not hmac.compare_digest(sig, expected):
        raise OAuthError("bad state signature")
    data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    if data["p"] != provider:
        raise OAuthError("state is for another provider")
    if data["e"] < (now or time.time()):
        raise OAuthError("state expired")
    return data["h"]


def authorize_url(provider: str, house_id: str) -> str:
    p = PROVIDERS[provider]
    if not p.configured:
        raise OAuthError(f"{provider.upper()}_CLIENT_ID / _SECRET are not set")
    cid, _ = p.creds()
    params = {"client_id": cid, "redirect_uri": redirect_uri(provider), "response_type": "code",
              "scope": " ".join(p.scopes), "state": sign_state(house_id, provider), **dict(p.extra)}
    return f"{p.authorize_url}?{urlencode(params)}"


def _token_request(provider: str, data: dict) -> dict:
    p = PROVIDERS[provider]
    cid, secret = p.creds()
    r = httpx.post(p.token_url, data={"client_id": cid, "client_secret": secret, **data}, timeout=TIMEOUT)
    if r.status_code >= 400:
        raise OAuthError(f"{provider} token request failed ({r.status_code})")
    return r.json()


def _account_label(provider: str, tokens: dict) -> str | None:
    try:
        if provider == "hubspot":
            r = httpx.get(f"https://api.hubapi.com/oauth/v1/access-tokens/{tokens['access_token']}", timeout=TIMEOUT)
            info = r.json() if r.status_code == 200 else {}
            return info.get("hub_domain") or (f"HubSpot {info['hub_id']}" if info.get("hub_id") else None)
        if provider == "google":
            r = httpx.get("https://openidconnect.googleapis.com/v1/userinfo",
                          headers={"Authorization": f"Bearer {tokens['access_token']}"}, timeout=TIMEOUT)
            return r.json().get("email") if r.status_code == 200 else None
    except httpx.HTTPError:
        return None
    return None


def complete(provider: str, code: str, state: str) -> str:
    """Exchange the code, store the tokens encrypted, return the house id."""
    house_id = verify_state(state, provider)
    tokens = _token_request(provider, {"grant_type": "authorization_code", "code": code,
                                       "redirect_uri": redirect_uri(provider)})
    houses.save_connection(house_id, provider, tokens["access_token"], tokens.get("refresh_token"),
                           tokens.get("expires_in"), _account_label(provider, tokens))
    return house_id


def access_token(house_id, provider: str) -> str | None:
    """A valid access token for this house, refreshed when needed. None if the house hasn't connected."""
    conn = houses.get_connection(house_id, provider)
    if not conn:
        return None
    exp = conn.get("expires_at")
    if exp is None or exp.timestamp() > time.time():
        return conn["access_token"]
    if not conn.get("refresh_token"):
        return None
    tokens = _token_request(provider, {"grant_type": "refresh_token", "refresh_token": conn["refresh_token"]})
    houses.save_connection(house_id, provider, tokens["access_token"], tokens.get("refresh_token"),
                           tokens.get("expires_in"), None)
    return tokens["access_token"]
