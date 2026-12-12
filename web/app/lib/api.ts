// Server-only helpers. The token has no NEXT_PUBLIC_ prefix, so it never reaches the browser.
const API = process.env.API_URL ?? "http://localhost:8000";
const TOKEN = process.env.DASHBOARD_TOKEN;

function headers(extra: Record<string, string> = {}): Record<string, string> {
  return { ...(TOKEN ? { Authorization: `Bearer ${TOKEN}` } : {}), ...extra };
}

export async function apiGet<T>(path: string): Promise<T> {
  const r = await fetch(`${API}${path}`, { cache: "no-store", headers: headers() });
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}

export async function apiGetOrNull<T>(path: string): Promise<T | null> {
  const r = await fetch(`${API}${path}`, { cache: "no-store", headers: headers() });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    method: "POST",
    cache: "no-store",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}

export type ClientRow = {
  id: string;
  name: string | null;
  home_city: string | null;
  tier: "new" | "repeat" | "vip";
  broker: string | null;
  updated_at: string;
  enquiry_status: string | null;
  destination: string | null;
  dates: string | null;
};

export type ClientDetail = {
  id: string;
  name: string | null;
  email: string | null;
  phone: string | null;
  home_city: string | null;
  languages: string | null;
  tier: "new" | "repeat" | "vip";
  party: string | null;
  broker: string | null;
  notes: string | null;
  guest_key: string;
  created_at: string;
  updated_at: string;
  preferences: { id: number; text: string; source: "concierge" | "staff"; created_at: string }[];
  enquiry: {
    sector: string | null;
    destination: string | null;
    dates: string | null;
    guests: number | null;
    budget_eur: number | null;
    wishes: string | null;
    score: number | null;
    status: string;
    updated_at: string;
  } | null;
  conversation: { role: "user" | "assistant"; text: string }[];
};

export const STATUS_LABEL: Record<string, string> = {
  needs_info: "In conversation",
  qualified: "Ready for a broker",
  below_minimum: "Closed with thanks",
  handed_over: "With a broker",
};

export const TIER_LABEL: Record<string, string> = { new: "New", repeat: "Returning", vip: "Private" };

export const channelOf = (guestKey: string) =>
  guestKey.startsWith("wa:") ? "WhatsApp" : guestKey.startsWith("voice:") ? "Telephone" : "Website";

export const eur = (n: number | null) =>
  n == null ? "—" : new Intl.NumberFormat("en-GB", { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(n);

export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
