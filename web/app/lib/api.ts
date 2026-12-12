import { cookies } from "next/headers";
import { redirect } from "next/navigation";

// Server-only. The access key lives in an httpOnly cookie and is sent to the API from the server, never from the browser.
export const API = process.env.API_URL ?? "http://localhost:8000";
export const KEY_COOKIE = "hg_key";

export async function accessKey(): Promise<string | null> {
  return (await cookies()).get(KEY_COOKIE)?.value ?? null;
}

async function headers(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  const key = await accessKey();
  return { ...(key ? { Authorization: `Bearer ${key}` } : {}), ...extra };
}

async function call(path: string, init: RequestInit = {}): Promise<Response> {
  const r = await fetch(`${API}${path}`, { cache: "no-store", ...init, headers: await headers(init.headers as Record<string, string>) });
  if (r.status === 401) redirect("/login");
  return r;
}

export async function apiGet<T>(path: string): Promise<T> {
  const r = await call(path);
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}

export async function apiGetOrNull<T>(path: string): Promise<T | null> {
  const r = await call(path);
  if (r.status === 404 || r.status === 400) return null;
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}

export async function apiPost<T>(path: string, body: unknown = {}): Promise<{ ok: boolean; status: number; data: T }> {
  const r = await call(path, { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });
  const data = await r.json().catch(() => ({}));
  return { ok: r.ok, status: r.status, data };
}

export type House = {
  id: string;
  slug: string;
  name: string;
  widget_key: string;
  accent: string;
  greeting: string | null;
  min_budget_eur: number;
  allowed_origins: string[];
  notify_email: string | null;
  timezone: string;
  whatsapp_number: string | null;
  whatsapp_status: "not_connected" | "pending" | "live" | "offline" | "failed";
  snippet: string;
  widget_src: string;
  connections: { provider: "hubspot" | "google"; account_label: string | null; connected_at: string }[];
  providers: Record<"hubspot" | "google", boolean>;
  whatsapp_available: boolean;
};

export type ClientRow = {
  id: string;
  name: string | null;
  house_name: string;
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

// Guest keys look like "<house id>:<channel>:<id>".
export const channelOf = (guestKey: string) => {
  const ch = guestKey.split(":")[1];
  return ch === "wa" ? "WhatsApp" : ch === "voice" ? "Telephone" : "Website";
};

export const eur = (n: number | null) =>
  n == null ? "—" : new Intl.NumberFormat("en-GB", { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(n);

export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
