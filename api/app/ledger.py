"""The client ledger: one private record per guest, kept for the house alone."""
from . import db
from .db import conn

CLIENT_COLUMNS = {"name", "email", "phone", "home_city", "languages", "tier", "party", "broker", "notes"}
# Fields the concierge (the model) may write. Staff notes and tier are set by people, never by the model.
CONCIERGE_CLIENT_COLUMNS = {"name", "email", "phone", "home_city", "languages", "party"}
ENQUIRY_COLUMNS = {"sector", "destination", "dates", "guests", "budget_eur", "wishes", "score", "status", "handed_to"}
TIERS = ("new", "repeat", "vip")


def _check(fields: dict, allowed: set[str], what: str) -> dict:
    fields = {k: v for k, v in fields.items() if v is not None}
    # Column names are interpolated into SQL (values never are), so only known columns may get through.
    if unknown := set(fields) - allowed:
        raise ValueError(f"unknown {what} columns: {sorted(unknown)}")
    return fields


def upsert_client(guest_key: str, **fields) -> dict:
    fields = _check(fields, CLIENT_COLUMNS, "client")
    cols = ["guest_key", *fields]
    updates = ", ".join(f"{k} = excluded.{k}" for k in fields) or "guest_key = excluded.guest_key"
    with conn() as c:
        return c.execute(
            f"insert into clients ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) "
            f"on conflict (guest_key) do update set {updates}, updated_at = now() returning *",
            [guest_key, *fields.values()],
        ).fetchone()


def update_client(client_id: str, **fields) -> dict | None:
    fields = _check(fields, CLIENT_COLUMNS, "client")
    if "tier" in fields and fields["tier"] not in TIERS:
        raise ValueError(f"tier must be one of {TIERS}")
    if not fields:
        return get_client_row(client_id)
    sets = ", ".join(f"{k} = %s" for k in fields)
    with conn() as c:
        return c.execute(
            f"update clients set {sets}, updated_at = now() where id = %s returning *",
            [*fields.values(), client_id],
        ).fetchone()


def get_client_row(client_id: str) -> dict | None:
    with conn() as c:
        return c.execute("select * from clients where id = %s", (client_id,)).fetchone()


def add_preference(client_id: str, text: str, source: str = "concierge") -> bool:
    """Returns False when the same preference was already on file."""
    text = text.strip()
    if not text:
        return False
    with conn() as c:
        row = c.execute(
            "insert into client_preferences (client_id, text, source) values (%s, %s, %s) "
            "on conflict do nothing returning id",
            (client_id, text[:300], source),
        ).fetchone()
        c.execute("update clients set updated_at = now() where id = %s", (client_id,))
    return row is not None


def get_enquiry(client_id: str) -> dict | None:
    with conn() as c:
        return c.execute("select * from enquiries where client_id = %s", (client_id,)).fetchone()


def upsert_enquiry(client_id: str, **fields) -> dict:
    fields = _check(fields, ENQUIRY_COLUMNS, "enquiry")
    cols = ["client_id", *fields]
    updates = ", ".join(f"{k} = excluded.{k}" for k in fields) or "client_id = excluded.client_id"
    with conn() as c:
        row = c.execute(
            f"insert into enquiries ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) "
            f"on conflict (client_id) do update set {updates}, updated_at = now() returning *",
            [client_id, *fields.values()],
        ).fetchone()
        c.execute("update clients set updated_at = now() where id = %s", (client_id,))
    return row


def list_clients(q: str | None = None, tier: str | None = None, limit: int = 100) -> list[dict]:
    where, params = [], []
    if tier:
        where.append("c.tier = %s")
        params.append(tier)
    if q and q.strip():
        like = f"%{q.strip()}%"
        where.append(
            "(c.name ilike %s or c.home_city ilike %s or c.email ilike %s "
            "or exists (select 1 from client_preferences p where p.client_id = c.id and p.text ilike %s))"
        )
        params += [like, like, like, like]
    sql = (
        "select c.id, c.name, c.home_city, c.tier, c.broker, c.updated_at, "
        "e.status as enquiry_status, e.destination, e.dates "
        "from clients c left join enquiries e on e.client_id = c.id "
        + (f"where {' and '.join(where)} " if where else "")
        + "order by c.updated_at desc limit %s"
    )
    with conn() as c:
        return c.execute(sql, [*params, min(max(limit, 1), 500)]).fetchall()


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text").strip()
    return ""


def get_client(client_id: str) -> dict | None:
    client = get_client_row(client_id)
    if not client:
        return None
    with conn() as c:
        prefs = c.execute(
            "select id, text, source, created_at from client_preferences where client_id = %s order by created_at",
            (client_id,),
        ).fetchall()
    history = db.load_history(client["guest_key"], limit=30)
    conversation = [
        {"role": m["role"], "text": t} for m in history if (t := _text_of(m["content"]))
    ]
    return {**client, "preferences": prefs, "enquiry": get_enquiry(client_id), "conversation": conversation}
