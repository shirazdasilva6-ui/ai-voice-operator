"""Public website concierge. Anyone may talk to it, so input is bounded and rate limited."""
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..concierge import chat
from ..config import get_settings

router = APIRouter(prefix="/concierge", tags=["concierge"])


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


class ChatIn(BaseModel):
    session_id: str = Field(min_length=36, max_length=36)
    message: str = Field(min_length=1, max_length=chat.MAX_GUEST_CHARS)


def _guest_key(session_id: str) -> str:
    try:
        return f"web:{uuid.UUID(session_id)}"
    except ValueError:
        raise HTTPException(422, "invalid session_id")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/session")
def new_session():
    """A fresh, unguessable id for one guest's conversation. The browser keeps it; the server never trusts anything else."""
    if not get_settings().concierge_public:
        raise HTTPException(404)
    return {"session_id": str(uuid.uuid4()), "message": chat.greeting()}


@router.post("/chat")
async def talk(body: ChatIn, request: Request):
    s = get_settings()
    if not s.concierge_public:
        raise HTTPException(404)
    key = _guest_key(body.session_id)
    if not limiter.allow(f"ip:{_client_ip(request)}", s.concierge_rate_per_minute * 3) or not limiter.allow(
        key, s.concierge_rate_per_minute
    ):
        raise HTTPException(429, "Please allow a moment before writing again.")
    text = await run_in_threadpool(chat.reply, key, body.message)
    return {"message": text}
