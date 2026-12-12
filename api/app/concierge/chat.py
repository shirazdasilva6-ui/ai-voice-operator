"""The concierge conversation loop: one guest, one turn at a time, every detail kept in the ledger."""
import json

import anthropic

from .. import db, ledger
from ..config import get_settings
from .prompts import CONCIERGE_PROMPT, FIRST_MESSAGE, known_guest_block
from .tools import TOOLS, run_tool

MAX_TOOL_ROUNDS = 5
MAX_GUEST_CHARS = 2000
FALLBACK = "Thank you. A member of the house will be in touch personally."


def greeting() -> str:
    return FIRST_MESSAGE.format(house=get_settings().concierge_house)


def system_prompt(guest_key: str) -> str:
    s = get_settings()
    client = ledger.upsert_client(guest_key)
    with db.conn() as c:
        prefs = [r["text"] for r in c.execute(
            "select text from client_preferences where client_id = %s order by created_at", (client["id"],)
        ).fetchall()]
    return CONCIERGE_PROMPT.format(house=s.concierge_house, known=known_guest_block(client, prefs))


def reply(guest_key: str, text: str) -> str:
    s = get_settings()
    text = (text or "").strip()[:MAX_GUEST_CHARS]
    if not text:
        return greeting()
    if not s.anthropic_api_key:
        return "[demo mode] Set ANTHROPIC_API_KEY to enable the concierge."
    client = anthropic.Anthropic(api_key=s.anthropic_api_key)

    system = system_prompt(guest_key)
    db.append_message(guest_key, "user", text)
    history = db.load_history(guest_key)

    for _ in range(MAX_TOOL_ROUNDS):
        resp = client.messages.create(
            model=s.llm_model,
            max_tokens=500,
            system=system,
            tools=TOOLS,
            messages=history,
        )
        assistant = [b.model_dump(exclude_none=True) for b in resp.content]
        history.append({"role": "assistant", "content": assistant})
        db.append_message(guest_key, "assistant", assistant)

        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text").strip() or FALLBACK

        results = [
            {"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(run_tool(b.name, b.input, guest_key))}
            for b in resp.content
            if b.type == "tool_use"
        ]
        history.append({"role": "user", "content": results})
        db.append_message(guest_key, "user", results)

    return FALLBACK
