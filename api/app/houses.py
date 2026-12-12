"""Houses (the firm's clients) and their connections."""
import re
from datetime import datetime, timedelta, timezone

from . import crypto
from .db import conn

# Fields a house's own staff may change in their settings.
EDITABLE = {"name", "accent", "greeting", "min_budget_eur", "allowed_origins", "notify_email", "timezone"}
# Everything else the API may set internally.
INTERNAL = EDITABLE | {
    "staff_token_hash", "twilio_subaccount_sid", "twilio_subaccount_token_enc", "whatsapp_number",
    "whatsapp_waba_id", "whatsapp_sender_sid", "whatsapp_status",
}
PROVIDERS = ("hubspot", "google")
PUBLIC_FIELDS = (
    "id", "slug", "name", "widget_key", "accent", "greeting", "min_budget_eur", "allowed_origins",
    "notify_email", "timezone", "whatsapp_number", "whatsapp_status", "created_at",
)


def public(house: dict) -> dict:
    """What a house's staff may see about their own house: never token hashes or encrypted secrets."""
    return {k: house.get(k) for k in PUBLIC_FIELDS}


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "house"


def create(name: str, slug: str | None = None, **fields) -> tuple[dict, str]:
    """Returns the house and its staff access key. The key is shown once; only its hash is kept."""
    fields = {k: v for k, v in fields.items() if v is not None}
    if unknown := set(fields) - EDITABLE:
        raise ValueError(f"unknown house fields: {sorted(unknown)}")
    token = crypto.new_staff_token()
    cols = {"slug": slug or slugify(name), "name": name, "widget_key": crypto.new_widget_key(),
            "staff_token_hash": crypto.hash_token(token), **fields}
    with conn() as c:
        row = c.execute(
            f"insert into houses ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) returning *",
            list(cols.values()),
        ).fetchone()
    return row, token


def update(house_id, **fields) -> dict | None:
    fields = {k: v for k, v in fields.items() if v is not None}
    if unknown := set(fields) - INTERNAL:
        raise ValueError(f"unknown house fields: {sorted(unknown)}")
    if not fields:
        return get(house_id)
    sets = ", ".join(f"{k} = %s" for k in fields)
    with conn() as c:
        return c.execute(
            f"update houses set {sets}, updated_at = now() where id = %s returning *", [*fields.values(), house_id]
        ).fetchone()


def rotate_staff_token(house_id) -> str | None:
    token = crypto.new_staff_token()
    return token if update(house_id, staff_token_hash=crypto.hash_token(token)) else None


def get(house_id) -> dict | None:
    with conn() as c:
        return c.execute("select * from houses where id = %s", (house_id,)).fetchone()


def all_houses() -> list[dict]:
    with conn() as c:
        return c.execute("select * from houses order by created_at").fetchall()


def by_staff_token(token: str) -> dict | None:
    if not token:
        return None
    with conn() as c:
        return c.execute(
            "select * from houses where staff_token_hash = %s and staff_token_hash <> ''", (crypto.hash_token(token),)
        ).fetchone()


def by_widget_key(key: str) -> dict | None:
    with conn() as c:
        return c.execute("select * from houses where widget_key = %s", (key,)).fetchone()


def by_whatsapp_number(number: str) -> dict | None:
    with conn() as c:
        return c.execute("select * from houses where whatsapp_number = %s", (number,)).fetchone()


def origin_allowed(house: dict, origin: str | None) -> bool:
    allowed = [o.rstrip("/").lower() for o in (house.get("allowed_origins") or [])]
    if not allowed or not origin:
        return True  # no list = any site; no Origin header = not a browser
    return origin.rstrip("/").lower() in allowed


# ---- OAuth connections ----

def save_connection(house_id, provider: str, access_token: str, refresh_token: str | None,
                    expires_in: int | None, account_label: str | None) -> None:
    if provider not in PROVIDERS:
        raise ValueError(provider)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in - 60) if expires_in else None
    with conn() as c:
        c.execute(
            """insert into house_connections (house_id, provider, access_token_enc, refresh_token_enc, expires_at, account_label)
               values (%s, %s, %s, %s, %s, %s)
               on conflict (house_id, provider) do update set
                 access_token_enc = excluded.access_token_enc,
                 refresh_token_enc = coalesce(excluded.refresh_token_enc, house_connections.refresh_token_enc),
                 expires_at = excluded.expires_at,
                 account_label = coalesce(excluded.account_label, house_connections.account_label),
                 connected_at = now()""",
            (house_id, provider, crypto.encrypt(access_token), crypto.encrypt(refresh_token), expires_at, account_label),
        )


def get_connection(house_id, provider: str) -> dict | None:
    with conn() as c:
        row = c.execute(
            "select * from house_connections where house_id = %s and provider = %s", (house_id, provider)
        ).fetchone()
    if not row:
        return None
    return {**row, "access_token": crypto.decrypt(row["access_token_enc"]),
            "refresh_token": crypto.decrypt(row["refresh_token_enc"])}


def list_connections(house_id) -> list[dict]:
    with conn() as c:
        return c.execute(
            "select provider, account_label, connected_at from house_connections where house_id = %s order by provider",
            (house_id,),
        ).fetchall()


def delete_connection(house_id, provider: str) -> bool:
    with conn() as c:
        return c.execute(
            "delete from house_connections where house_id = %s and provider = %s returning provider", (house_id, provider)
        ).fetchone() is not None
