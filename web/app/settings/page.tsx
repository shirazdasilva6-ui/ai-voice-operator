import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";

import Bar from "../components/Bar";
import { accessKey, apiGetOrNull, apiPost, House } from "../lib/api";
import CopyBox from "./CopyBox";
import WhatsAppConnect from "./WhatsAppConnect";

export const dynamic = "force-dynamic";
export const metadata = { title: "Settings · Haygon & Co." };

const PROVIDERS = [
  { id: "hubspot", name: "HubSpot", what: "Every guest handed to a broker becomes a HubSpot contact, with the request as a note." },
  { id: "google", name: "Google Calendar", what: "A twenty-minute hold appears in the broker's calendar for the first call." },
] as const;

const WA_LABEL: Record<House["whatsapp_status"], string> = {
  not_connected: "Not connected",
  pending: "Awaiting approval from Meta",
  live: "Live",
  offline: "Offline",
  failed: "Refused",
};

const text = (f: FormData, k: string) => {
  const v = f.get(k);
  return typeof v === "string" ? v.trim() : "";
};

function back(params: Record<string, string>): never {
  redirect(`/settings?${new URLSearchParams(params)}`);
}

async function saveHouse(form: FormData) {
  "use server";
  const budget = Number(text(form, "min_budget_eur").replace(/[^\d]/g, ""));
  const r = await apiPost("/houses/me", {
    name: text(form, "name") || undefined,
    accent: text(form, "accent") || undefined,
    greeting: text(form, "greeting") || undefined,
    min_budget_eur: Number.isFinite(budget) && text(form, "min_budget_eur") ? budget : undefined,
    notify_email: text(form, "notify_email") || undefined,
    timezone: text(form, "timezone") || undefined,
    allowed_origins: text(form, "allowed_origins").split(/[\s,]+/).filter(Boolean),
  });
  revalidatePath("/settings");
  back(r.ok ? { saved: "house" } : { error: "house" });
}

async function connect(form: FormData) {
  "use server";
  const r = await apiPost<{ url?: string }>(`/houses/me/connections/${encodeURIComponent(text(form, "provider"))}/start`);
  if (r.ok && r.data.url) redirect(r.data.url);
  back({ error: text(form, "provider") });
}

async function disconnect(form: FormData) {
  "use server";
  await apiPost(`/houses/me/connections/${encodeURIComponent(text(form, "provider"))}/disconnect`);
  revalidatePath("/settings");
  back({ saved: "disconnected" });
}

async function registerWhatsApp(form: FormData) {
  "use server";
  const r = await apiPost("/houses/me/whatsapp", {
    waba_id: text(form, "waba_id"),
    phone_number: text(form, "phone_number"),
    display_name: text(form, "display_name"),
  });
  revalidatePath("/settings");
  back(r.ok ? { saved: "whatsapp" } : { error: "whatsapp" });
}

async function refreshWhatsApp() {
  "use server";
  await apiPost("/houses/me/whatsapp/refresh");
  revalidatePath("/settings");
  back({});
}

const MESSAGES: Record<string, string> = {
  house: "Your settings are saved.",
  whatsapp: "Your number is registered. Meta usually approves it within a few minutes.",
  disconnected: "Disconnected.",
  hubspot: "HubSpot is connected.",
  google: "Google Calendar is connected.",
};
const ERRORS: Record<string, string> = {
  house: "Some settings could not be saved. Kindly check them.",
  whatsapp: "WhatsApp registration did not go through. Check the number and account id, then try again.",
  hubspot: "HubSpot could not be connected.",
  google: "Google Calendar could not be connected.",
};

export default async function Settings({ searchParams }: { searchParams: Promise<Record<string, string>> }) {
  if (!(await accessKey())) redirect("/login");
  const sp = await searchParams;
  const house = await apiGetOrNull<House>("/houses/me");
  if (!house) {
    return (
      <div className="hg">
        <Bar on="settings" />
        <main className="hg-main narrow">
          <h1 className="hg-title">Settings</h1>
          <p className="hg-lede">You are signed in as the firm. Sign in with a house&apos;s own access key to manage that house.</p>
        </main>
      </div>
    );
  }
  const connected = Object.fromEntries(house.connections.map((c) => [c.provider, c]));
  const ok = sp.saved ?? sp.connected;

  return (
    <div className="hg">
      <Bar on="settings" house={house.name} />
      <main className="hg-main">
        <p className="hg-eyebrow">SETTINGS</p>
        <h1 className="hg-title">{house.name}</h1>
        {ok && MESSAGES[ok] && <p className="hg-ok">{MESSAGES[ok]}</p>}
        {sp.error && <p className="hg-error">{ERRORS[sp.error] ?? "That did not go through."}</p>}

        <div className="hg-grid">
          <section className="hg-card">
            <h2>Your website</h2>
            <p className="hg-muted">Ask your web developer to paste this line before the closing &lt;/body&gt; tag of every page. The concierge appears as a quiet button in the corner.</p>
            <CopyBox text={house.snippet} />
          </section>

          <section className="hg-card">
            <h2>WhatsApp</h2>
            <dl>
              <dt>Status</dt><dd>{WA_LABEL[house.whatsapp_status]}</dd>
              <dt>Number</dt><dd>{house.whatsapp_number ?? "—"}</dd>
            </dl>
            {house.whatsapp_status === "pending" && (
              <form action={refreshWhatsApp} className="hg-inline"><button type="submit">Check again</button></form>
            )}
            {house.whatsapp_available ? (
              house.whatsapp_status !== "live" && <WhatsAppConnect action={registerWhatsApp} houseName={house.name} />
            ) : (
              <p className="hg-muted">WhatsApp connection is being prepared by Haygon &amp; Co. We shall let you know.</p>
            )}
          </section>

          <section className="hg-card">
            <h2>Connected accounts</h2>
            <ul className="hg-conns">
              {PROVIDERS.map((p) => (
                <li key={p.id}>
                  <div>
                    <strong>{p.name}</strong>
                    <div className="hg-muted">{connected[p.id] ? `Connected${connected[p.id].account_label ? ` · ${connected[p.id].account_label}` : ""}` : p.what}</div>
                  </div>
                  <form action={connected[p.id] ? disconnect : connect}>
                    <input type="hidden" name="provider" value={p.id} />
                    <button type="submit" disabled={!connected[p.id] && !house.providers[p.id]}>
                      {connected[p.id] ? "Disconnect" : "Connect"}
                    </button>
                  </form>
                </li>
              ))}
            </ul>
          </section>

          <section className="hg-card">
            <h2>The house</h2>
            <form action={saveHouse} className="hg-form">
              <label>Name<input name="name" defaultValue={house.name} maxLength={80} /></label>
              <label>House colour<input name="accent" type="color" defaultValue={house.accent} /></label>
              <label>Greeting (optional)<input name="greeting" defaultValue={house.greeting ?? ""} maxLength={300} placeholder="Good day. How may we be of service?" /></label>
              <label>Smallest request a broker takes (EUR)<input name="min_budget_eur" defaultValue={String(house.min_budget_eur)} inputMode="numeric" /></label>
              <label>Hand-overs are emailed to<input name="notify_email" type="email" defaultValue={house.notify_email ?? ""} /></label>
              <label>Time zone<input name="timezone" defaultValue={house.timezone} placeholder="Europe/Monaco" /></label>
              <label>Websites allowed to show the concierge (one per line; leave empty for any)
                <textarea name="allowed_origins" rows={3} defaultValue={house.allowed_origins.join("\n")} placeholder="https://www.yourhouse.com" />
              </label>
              <button type="submit">Save</button>
            </form>
          </section>
        </div>
      </main>
    </div>
  );
}
