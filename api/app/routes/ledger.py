"""The client ledger for the house's staff. Never public."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import ledger
from ..security import require_dashboard_token

router = APIRouter(prefix="/ledger", tags=["ledger"], dependencies=[Depends(require_dashboard_token)])


def _id(client_id: str) -> str:
    try:
        return str(uuid.UUID(client_id))
    except ValueError:
        raise HTTPException(404, "client not found")


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    home_city: str | None = Field(default=None, max_length=120)
    languages: str | None = Field(default=None, max_length=120)
    party: str | None = Field(default=None, max_length=300)
    tier: str | None = Field(default=None, pattern="^(new|repeat|vip)$")
    broker: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=5000)


class PreferenceIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)


@router.get("/clients")
def clients(q: str | None = None, tier: str | None = None, limit: int = 100):
    if tier and tier not in ledger.TIERS:
        raise HTTPException(422, f"tier must be one of {ledger.TIERS}")
    return ledger.list_clients(q=q, tier=tier, limit=limit)


@router.get("/clients/{client_id}")
def client(client_id: str):
    found = ledger.get_client(_id(client_id))
    if not found:
        raise HTTPException(404, "client not found")
    return found


@router.post("/clients/{client_id}")
def update(client_id: str, body: ClientUpdate):
    row = ledger.update_client(_id(client_id), **body.model_dump(exclude_none=True))
    if not row:
        raise HTTPException(404, "client not found")
    return row


@router.post("/clients/{client_id}/preferences")
def add_preference(client_id: str, body: PreferenceIn):
    cid = _id(client_id)
    if not ledger.get_client_row(cid):
        raise HTTPException(404, "client not found")
    return {"added": ledger.add_preference(cid, body.text, source="staff")}
