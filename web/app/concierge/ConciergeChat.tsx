"use client";

import { FormEvent, useEffect, useRef, useState } from "react";

// The browser talks to the API directly, so the per-visitor rate limit sees each guest's own address.
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const KEY = "haygon.concierge.session";

type Line = { role: "guest" | "concierge"; text: string };

function stored(): string | null {
  try {
    return sessionStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export default function ConciergeChat() {
  const [session, setSession] = useState<string | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(`${API}/concierge/session`, { method: "POST" });
        const data = await r.json();
        const sid = stored() ?? data.session_id;
        try {
          sessionStorage.setItem(KEY, sid);
        } catch {}
        setSession(sid);
        setLines([{ role: "concierge", text: data.message }]);
      } catch {
        setLines([{ role: "concierge", text: "The concierge is resting for a moment. Kindly try again shortly." }]);
      }
    })();
  }, []);

  useEffect(() => end.current?.scrollIntoView({ behavior: "smooth", block: "end" }), [lines]);

  async function send(ev: FormEvent) {
    ev.preventDefault();
    const text = draft.trim();
    if (!text || !session || busy) return;
    setDraft("");
    setBusy(true);
    setLines((l) => [...l, { role: "guest", text }]);
    try {
      const r = await fetch(`${API}/concierge/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: session, message: text }),
      });
      const data = await r.json().catch(() => ({}));
      const reply = r.ok ? data.message : r.status === 429 ? "Please allow a moment before writing again." : "Forgive us, that did not reach the house. Kindly try once more.";
      setLines((l) => [...l, { role: "concierge", text: reply }]);
    } catch {
      setLines((l) => [...l, { role: "concierge", text: "Forgive us, that did not reach the house. Kindly try once more." }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="hg-chat">
      <div className="hg-chat-log" aria-live="polite">
        {lines.map((l, i) => (
          <div key={i} className={`hg-msg ${l.role}`}>
            <span className="who">{l.role === "guest" ? "You" : "Concierge"}</span>
            <p>{l.text}</p>
          </div>
        ))}
        {busy && <div className="hg-msg concierge pending"><span className="who">Concierge</span><p>…</p></div>}
        <div ref={end} />
      </div>
      <form onSubmit={send} className="hg-chat-form">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          maxLength={2000}
          placeholder="Write to the concierge"
          aria-label="Your message"
          disabled={!session}
        />
        <button type="submit" disabled={!session || busy || !draft.trim()}>Send</button>
      </form>
      <p className="hg-disclose">You are writing to our AI concierge. A broker reviews every request personally.</p>
    </div>
  );
}
