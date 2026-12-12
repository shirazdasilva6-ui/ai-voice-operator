import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { API, KEY_COOKIE } from "../lib/api";

export const dynamic = "force-dynamic";
export const metadata = { title: "Sign in · Haygon & Co." };

async function signIn(form: FormData) {
  "use server";
  const key = String(form.get("key") ?? "").trim();
  if (!key) redirect("/login?error=1");
  // The same check the API makes on every request: a key that opens the ledger is a valid key.
  const r = await fetch(`${API}/ledger/clients?limit=1`, { cache: "no-store", headers: { Authorization: `Bearer ${key}` } });
  if (!r.ok) redirect("/login?error=1");
  (await cookies()).set(KEY_COOKIE, key, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 30,
  });
  redirect("/ledger");
}

export default async function Login({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  return (
    <div className="hg">
      <header className="hg-bar"><span className="hg-mark">HAYGON &amp; CO.</span></header>
      <main className="hg-main narrow">
        <p className="hg-eyebrow">PRIVATE ACCESS</p>
        <h1 className="hg-title">Welcome back</h1>
        <p className="hg-lede">Enter the access key your house was given.</p>
        <form action={signIn} className="hg-form hg-card">
          <label>Access key
            <input name="key" type="password" autoComplete="current-password" required />
          </label>
          {error && <p className="hg-error">That key was not recognised.</p>}
          <button type="submit">Enter</button>
        </form>
      </main>
    </div>
  );
}
