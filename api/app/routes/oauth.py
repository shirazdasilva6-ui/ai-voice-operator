"""Where HubSpot and Google send the house back after they approve access."""
import logging
from urllib.parse import urlencode

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse

from ..config import get_settings
from ..integrations import oauth

log = logging.getLogger(__name__)
router = APIRouter(prefix="/oauth", tags=["oauth"])


def _back(**params) -> RedirectResponse:
    return RedirectResponse(f"{get_settings().web_origin}/settings?{urlencode(params)}", status_code=303)


@router.get("/{provider}/callback")
async def callback(provider: str, code: str | None = None, state: str | None = None, error: str | None = None):
    if provider not in oauth.PROVIDERS:
        return _back(error="unknown")
    if error or not code or not state:
        return _back(error=provider)  # the house declined, or the provider refused
    try:
        await run_in_threadpool(oauth.complete, provider, code, state)
    except oauth.OAuthError as e:
        log.warning("oauth %s callback refused: %s", provider, e)
        return _back(error=provider)
    except Exception:
        log.exception("oauth %s callback failed", provider)
        return _back(error=provider)
    return _back(connected=provider)
