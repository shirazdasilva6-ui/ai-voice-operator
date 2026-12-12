import hmac
import uuid
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException

from .config import get_settings


def secret_matches(given: str | None, expected: str) -> bool:
    """Constant-time comparison: `!=` returns faster the earlier the strings differ, which leaks the secret byte by byte."""
    return bool(given) and hmac.compare_digest(given.encode(), expected.encode())


def require_dashboard_token(authorization: str | None = Header(default=None)) -> None:
    token = get_settings().dashboard_token
    if not token:
        return  # local demo mode; production_problems() refuses to start without one
    if not authorization or not secret_matches(authorization.removeprefix("Bearer "), token):
        raise HTTPException(401, "missing or invalid dashboard token")


@dataclass
class Scope:
    """Who is calling the staff API: the firm's admin (every house) or one house's staff (theirs only)."""

    house: dict | None
    admin: bool

    @property
    def house_id(self):
        return self.house["id"] if self.house else None


def require_scope(authorization: str | None = Header(default=None), x_house_id: str | None = Header(default=None)) -> Scope:
    from . import houses  # local import: houses needs the DB pool, security is imported by everything

    token = (authorization or "").removeprefix("Bearer ").strip()
    admin_token = get_settings().dashboard_token
    if (not admin_token and not token) or (admin_token and secret_matches(token, admin_token)):
        # Admin (or local demo mode). May act as one house by naming it.
        house = None
        if x_house_id:
            try:
                house = houses.get(str(uuid.UUID(x_house_id)))
            except ValueError:
                house = None
            if not house:
                raise HTTPException(404, "house not found")
        return Scope(house=house, admin=True)
    # Staff keys look like "hg_..."; anything else is refused without a database lookup.
    house = houses.by_staff_token(token) if token.startswith("hg_") else None
    if not house:
        raise HTTPException(401, "missing or invalid access key")
    return Scope(house=house, admin=False)


def require_house(scope: Scope = Depends(require_scope)) -> Scope:
    """Endpoints about one house's own settings need a house, even for the admin."""
    if not scope.house:
        raise HTTPException(400, "name a house with the X-House-Id header")
    return scope


def require_admin(scope: Scope = Depends(require_scope)) -> Scope:
    if not scope.admin:
        raise HTTPException(403, "admin only")
    return scope
