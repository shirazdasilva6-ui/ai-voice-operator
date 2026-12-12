import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { KEY_COOKIE } from "../lib/api";

async function signOut() {
  "use server";
  (await cookies()).delete(KEY_COOKIE);
  redirect("/login");
}

export default function Bar({ on, house }: { on: "ledger" | "settings" | "concierge"; house?: string }) {
  return (
    <header className="hg-bar">
      <span className="hg-mark">{house ? house.toUpperCase() : "HAYGON & CO."}</span>
      <nav>
        <Link href="/ledger" className={on === "ledger" ? "on" : ""}>Ledger</Link>
        <Link href="/concierge" className={on === "concierge" ? "on" : ""}>Concierge</Link>
        <Link href="/settings" className={on === "settings" ? "on" : ""}>Settings</Link>
        <form action={signOut}><button type="submit" className="hg-link">Sign out</button></form>
      </nav>
    </header>
  );
}
