from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool

from .. import crypto, houses, ledger
from ..agent import chat
from ..concierge import chat as concierge_chat
from ..config import get_settings
from ..db import conn
from ..integrations import twilio_client

router = APIRouter(tags=["whatsapp"])


def _default_house() -> dict | None:
    with conn() as c:
        return c.execute("select * from houses where slug = 'default'").fetchone()


@router.post("/whatsapp/webhook")
async def inbound(request: Request):
    form = {k: str(v) for k, v in (await request.form()).items()}
    url = f"{get_settings().public_base_url}/whatsapp/webhook"

    # A message to a house's own number is signed with that house's Twilio subaccount token.
    to = form.get("To", "").removeprefix("whatsapp:")
    house = await run_in_threadpool(houses.by_whatsapp_number, to) if to else None
    token = crypto.decrypt(house["twilio_subaccount_token_enc"]) if house and house.get("twilio_subaccount_token_enc") else None
    if not twilio_client.is_valid_signature(url, form, request.headers.get("X-Twilio-Signature", ""), token):
        raise HTTPException(403, "invalid Twilio signature")

    phone = form.get("From", "").removeprefix("whatsapp:")
    body = form.get("Body", "")
    if house is None and get_settings().whatsapp_agent == "concierge":
        house = await run_in_threadpool(_default_house)
    if house is not None:
        # The key carries the house, so the concierge and Ava never share a conversation, nor do two houses.
        text = await run_in_threadpool(concierge_chat.reply, house, ledger.guest_key(house["id"], "wa", phone), body)
    else:
        text = await run_in_threadpool(chat.reply, phone, body)
    twiml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{escape(text)}</Message></Response>'
    return Response(twiml, media_type="application/xml")
