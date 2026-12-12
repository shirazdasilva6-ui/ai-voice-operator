"""Public concierge for every house's website. Anyone may talk to it, so input is bounded and rate limited."""
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import houses, ledger
from ..concierge import chat
from ..config import get_settings

router = APIRouter(tags=["concierge"])
WIDGET_JS = (Path(__file__).resolve().parent.parent / "concierge" / "widget.js").read_text()


class RateLimiter:
    """Sliding window per key, in memory. Good for one instance; put a shared store in front when scaling out."""

    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_s: float = 60.0) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


class SessionIn(BaseModel):
    house: str = Field(min_length=8, max_length=64)


class ChatIn(BaseModel):
    house: str = Field(min_length=8, max_length=64)
    session_id: str = Field(min_length=36, max_length=36)
    message: str = Field(min_length=1, max_length=chat.MAX_GUEST_CHARS)


def _enabled() -> None:
    if not get_settings().concierge_public:
        raise HTTPException(404)


def _house(widget_key: str, request: Request) -> dict:
    house = houses.by_widget_key(widget_key)
    if not house:
        raise HTTPException(404, "unknown house")
    origin = request.headers.get("origin")
    portal = get_settings().web_origin.rstrip("/").lower()
    # The house's own portal may always preview its widget.
    if not (origin and origin.rstrip("/").lower() == portal) and not houses.origin_allowed(house, origin):
        raise HTTPException(403, "this website is not allowed to use this concierge")
    return house


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/widget.js")
def widget():
    _enabled()
    return Response(WIDGET_JS, media_type="application/javascript", headers={"Cache-Control": "public, max-age=300"})


@router.post("/concierge/session")
def new_session(body: SessionIn, request: Request):
    """A fresh, unguessable id for one guest's conversation, with the house's name and colour for the widget."""
    _enabled()
    if not limiter.allow(f"session-ip:{_client_ip(request)}", get_settings().concierge_rate_per_minute * 3):
        raise HTTPException(429, "Please allow a moment.")
    house = _house(body.house, request)
    return {
        "session_id": str(uuid.uuid4()),
        "message": chat.greeting(house),
        "house": {"name": house["name"], "accent": house["accent"]},
    }


@router.post("/concierge/chat")
async def talk(body: ChatIn, request: Request):
    s = get_settings()
    _enabled()
    try:
        sid = str(uuid.UUID(body.session_id))
    except ValueError:
        raise HTTPException(422, "invalid session_id")
    house = await run_in_threadpool(_house, body.house, request)
    key = ledger.guest_key(house["id"], "web", sid)
    if not limiter.allow(f"ip:{_client_ip(request)}", s.concierge_rate_per_minute * 3) or not limiter.allow(
        key, s.concierge_rate_per_minute
    ):
        raise HTTPException(429, "Please allow a moment before writing again.")
    text = await run_in_threadpool(chat.reply, house, key, body.message)
    return {"message": text}
