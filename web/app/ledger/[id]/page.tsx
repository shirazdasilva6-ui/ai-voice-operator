import Link from "next/link";
import { notFound } from "next/navigation";
import { revalidatePath } from "next/cache";

import { apiGetOrNull, apiPost, channelOf, ClientDetail, day, eur, STATUS_LABEL, TIER_LABEL } from "../../lib/api";

export const dynamic = "force-dynamic";
export const metadata = { title: "Guest · Haygon & Co." };

const field = (v: FormDataEntryValue | null) => (typeof v === "string" && v.trim() ? v.trim() : undefined);

export default async function Guest({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const g = await apiGetOrNull<ClientDetail>(`/ledger/clients/${encodeURIComponent(id)}`);
  if (!g) notFound();

  async function saveStanding(form: FormData) {
    "use server";
    await apiPost(`/ledger/clients/${encodeURIComponent(id)}`, {
      tier: field(form.get("tier")),
      broker: field(form.get("broker")),
      notes: typeof form.get("notes") === "string" ? String(form.get("notes")) : undefined,
    });
    revalidatePath(`/ledger/${id}`);
  }

  async function addPreference(form: FormData) {
    "use server";
    const text = field(form.get("text"));
    if (text) await apiPost(`/ledger/clients/${encodeURIComponent(id)}/preferences`, { text });
    revalidatePath(`/ledger/${id}`);
  }

  const e = g.enquiry;
  return (
    <div className="hg">
      <header className="hg-bar">
        <span className="hg-mark">HAYGON &amp; CO.</span>
        <nav>
          <Link href="/ledger" className="on">Ledger</Link>
          <Link href="/concierge">Concierge</Link>
        </nav>
      </header>

      <main className="hg-main">
        <p className="hg-eyebrow"><Link href="/ledger">← THE LEDGER</Link></p>
        <h1 className="hg-title">{g.name ?? "Unnamed guest"}</h1>
        <p className="hg-lede">
          <span className={`hg-tier ${g.tier}`}>{TIER_LABEL[g.tier]}</span>
          {" "}First written {day(g.created_at)} by {channelOf(g.guest_key)}
        </p>

        <div className="hg-grid">
          <section className="hg-card">
            <h2>The guest</h2>
            <dl>
              <dt>Home</dt><dd>{g.home_city ?? "—"}</dd>
              <dt>Languages</dt><dd>{g.languages ?? "—"}</dd>
              <dt>Travels with</dt><dd>{g.party ?? "—"}</dd>
              <dt>Email</dt><dd>{g.email ?? "—"}</dd>
              <dt>Telephone</dt><dd>{g.phone ?? "—"}</dd>
            </dl>
          </section>

          <section className="hg-card">
            <h2>Current request</h2>
            {e ? (
              <dl>
                <dt>Status</dt><dd>{STATUS_LABEL[e.status] ?? e.status}</dd>
                <dt>Kind</dt><dd className="cap">{e.sector ?? "—"}</dd>
                <dt>Where</dt><dd>{e.destination ?? "—"}</dd>
                <dt>When</dt><dd>{e.dates ?? "—"}</dd>
                <dt>Party</dt><dd>{e.guests ?? "—"}</dd>
                <dt>Budget</dt><dd>{eur(e.budget_eur)}</dd>
                <dt>Wishes</dt><dd>{e.wishes ?? "—"}</dd>
                <dt>Readiness</dt><dd>{e.score ?? "—"} / 100</dd>
              </dl>
            ) : (
              <p className="hg-muted">No request yet.</p>
            )}
          </section>

          <section className="hg-card">
            <h2>Preferences</h2>
            {g.preferences.length ? (
              <ul className="hg-prefs">
                {g.preferences.map((p) => (
                  <li key={p.id}>{p.text}<span className="hg-muted"> · {p.source === "staff" ? "noted by the house" : "told to the concierge"}</span></li>
                ))}
              </ul>
            ) : (
              <p className="hg-muted">None noted yet.</p>
            )}
            <form action={addPreference} className="hg-inline">
              <input name="text" maxLength={300} placeholder="Add a preference" aria-label="New preference" />
              <button type="submit">Note</button>
            </form>
          </section>

          <section className="hg-card">
            <h2>For the house</h2>
            <form action={saveStanding} className="hg-form">
              <label>Standing
                <select name="tier" defaultValue={g.tier}>
                  <option value="new">New</option>
                  <option value="repeat">Returning</option>
                  <option value="vip">Private</option>
                </select>
              </label>
              <label>Broker
                <input name="broker" defaultValue={g.broker ?? ""} maxLength={120} />
              </label>
              <label>Private notes (never shown to the concierge)
                <textarea name="notes" defaultValue={g.notes ?? ""} rows={4} maxLength={5000} />
              </label>
              <button type="submit">Save</button>
            </form>
          </section>
        </div>

        <section className="hg-card hg-wide">
          <h2>Correspondence</h2>
          {g.conversation.length ? (
            <ol className="hg-thread">
              {g.conversation.map((m, i) => (
                <li key={i} className={m.role}>
                  <span className="who">{m.role === "user" ? g.name ?? "Guest" : "Concierge"}</span>
                  <p>{m.text}</p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="hg-muted">No correspondence on file.</p>
          )}
        </section>
      </main>
    </div>
  );
}
