"""Houses: created by the firm's admin, then each house manages its own settings and connections."""
import logging
import re
import uuid
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, field_validator

from .. import crypto, houses
from ..config import get_settings
from ..integrations import oauth, whatsapp_senders
from ..security import Scope, require_admin, require_house

log = logging.getLogger(__name__)
router = APIRouter(prefix="/houses", tags=["houses"])

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
ORIGIN = re.compile(r"^https?://[a-z0-9.-]+(:\d{1,5})?$")
E164 = re.compile(r"^\+[1-9]\d{6,14}$")


def snippet(house: dict) -> str:
    return f'<script src="{get_settings().public_base_url}/widget.js" data-house="{house["widget_key"]}" async></script>'


class Settings(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    accent: str | None = None
    greeting: str | None = Field(default=None, max_length=300)
    min_budget_eur: int | None = Field(default=None, ge=0, le=100_000_000)
    allowed_origins: list[str] | None = Field(default=None, max_length=20)
    notify_email: str | None = Field(default=None, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("accent")
    @classmethod
    def _accent(cls, v):
        if v is not None and not HEX.match(v):
            raise ValueError("accent must look like #1f3a2e")
        return v

    @field_validator("allowed_origins")
    @classmethod
    def _origins(cls, v):
        if v is None:
            return v
        out = [o.strip().rstrip("/").lower() for o in v if o.strip()]
        for o in out:
            if not ORIGIN.match(o):
                raise ValueError(f"{o!r} is not a website origin like https://www.example.com")
        return out

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v is not None:
            try:
                ZoneInfo(v)
            except Exception:
                raise ValueError("unknown time zone, e.g. Europe/Monaco")
        return v


class NewHouse(Settings):
    name: str = Field(min_length=2, max_length=80)
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9-]{2,48}$")


class WhatsAppIn(BaseModel):
    phone_number: str
    waba_id: str = Field(pattern=r"^\d{5,25}$")
    display_name: str = Field(min_length=3, max_length=60)

    @field_validator("phone_number")
    @classmethod
    def _e164(cls, v):
        v = re.sub(r"[\s()-]", "", v)
        if not E164.match(v):
            raise ValueError("use international format, e.g. +37793001234")
        return v


def _me(house: dict) -> dict:
    return {
        **houses.public(house),
        "snippet": snippet(house),
        "widget_src": f"{get_settings().public_base_url}/widget.js",
        "connections": houses.list_connections(house["id"]),
        "providers": {name: p.configured for name, p in oauth.PROVIDERS.items()},
        "whatsapp_available": bool(get_settings().twilio_account_sid and get_settings().token_encryption_key),
    }


# ---- admin ----

@router.post("")
def create_house(body: NewHouse, _: Scope = Depends(require_admin)):
    try:
        house, key = houses.create(**body.model_dump(exclude_none=True))
    except Exception as e:
        if "unique" in str(e).lower():
            raise HTTPException(409, "a house with that slug already exists")
        raise
    # The access key is shown once. Only its hash is stored.
    return {"house": houses.public(house), "staff_access_key": key, "snippet": snippet(house)}


@router.get("")
def list_houses(_: Scope = Depends(require_admin)):
    return [houses.public(h) for h in houses.all_houses()]


@router.post("/{house_id}/rotate-key")
def rotate_key(house_id: str, _: Scope = Depends(require_admin)):
    try:
        hid = str(uuid.UUID(house_id))
    except ValueError:
        raise HTTPException(404, "house not found")
    key = houses.rotate_staff_token(hid)
    if not key:
        raise HTTPException(404, "house not found")
    return {"staff_access_key": key}


# ---- a house's own settings ----

@router.get("/me")
def me(scope: Scope = Depends(require_house)):
    return _me(scope.house)


@router.post("/me")
def update_me(body: Settings, scope: Scope = Depends(require_house)):
    house = houses.update(scope.house_id, **body.model_dump(exclude_none=True))
    return _me(house)


@router.post("/me/connections/{provider}/start")
def start_connection(provider: str, scope: Scope = Depends(require_house)):
    if provider not in oauth.PROVIDERS:
        raise HTTPException(404, "unknown provider")
    try:
        return {"url": oauth.authorize_url(provider, scope.house_id)}
    except oauth.OAuthError as e:
        raise HTTPException(503, str(e))


@router.post("/me/connections/{provider}/disconnect")
def disconnect(provider: str, scope: Scope = Depends(require_house)):
    if provider not in oauth.PROVIDERS:
        raise HTTPException(404, "unknown provider")
    return {"disconnected": houses.delete_connection(scope.house_id, provider)}


@router.post("/me/whatsapp")
async def connect_whatsapp(body: WhatsAppIn, scope: Scope = Depends(require_house)):
    """Called after the house finishes Meta's Embedded Signup in the portal (which gives the WABA id)."""
    return await run_in_threadpool(_connect_whatsapp, scope.house, body)


def _connect_whatsapp(house: dict, body: WhatsAppIn) -> dict:
    other = houses.by_whatsapp_number(body.phone_number)
    if other and other["id"] != house["id"]:
        raise HTTPException(409, "that number is already connected to another house")
    try:
        if house.get("twilio_subaccount_sid"):
            sub_sid, sub_token = house["twilio_subaccount_sid"], crypto.decrypt(house["twilio_subaccount_token_enc"])
        else:
            sub_sid, sub_token = whatsapp_senders.create_subaccount(f"Haygon house {house['slug']}")
            # Saved before the next call, so a failure below never creates a second subaccount.
            houses.update(house["id"], twilio_subaccount_sid=sub_sid, twilio_subaccount_token_enc=crypto.encrypt(sub_token))
        sender = whatsapp_senders.create_sender(sub_sid, sub_token, body.phone_number, body.waba_id, body.display_name)
    except (whatsapp_senders.NotConfigured, crypto.NotConfigured) as e:
        raise HTTPException(503, str(e))
    except httpx.HTTPStatusError as e:
        log.warning("WhatsApp sender registration failed for house %s: %s", house["id"], e.response.text[:500])
        raise HTTPException(502, "WhatsApp registration was refused. Check the number and the Meta account, then try again.")
    status = whatsapp_senders.status_label(sender.get("status"))
    houses.update(house["id"], whatsapp_number=body.phone_number, whatsapp_waba_id=body.waba_id,
                  whatsapp_sender_sid=sender.get("sid"), whatsapp_status=status)
    return _me(houses.get(house["id"]))


@router.post("/me/whatsapp/refresh")
async def refresh_whatsapp(scope: Scope = Depends(require_house)):
    return await run_in_threadpool(_refresh_whatsapp, scope.house)


def _refresh_whatsapp(house: dict) -> dict:
    if not house.get("whatsapp_sender_sid"):
        return _me(house)
    try:
        sender = whatsapp_senders.fetch_sender(
            house["twilio_subaccount_sid"], crypto.decrypt(house["twilio_subaccount_token_enc"]), house["whatsapp_sender_sid"]
        )
    except (httpx.HTTPError, crypto.NotConfigured):
        log.exception("could not refresh WhatsApp status for house %s", house["id"])
        raise HTTPException(502, "Could not reach WhatsApp just now.")
    houses.update(house["id"], whatsapp_status=whatsapp_senders.status_label(sender.get("status")))
    return _me(houses.get(house["id"]))
