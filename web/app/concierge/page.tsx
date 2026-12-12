import Link from "next/link";

import ConciergeChat from "./ConciergeChat";

export const metadata = { title: "Private concierge · Haygon & Co." };

export default function Concierge() {
  return (
    <div className="hg">
      <header className="hg-bar">
        <span className="hg-mark">HAYGON &amp; CO.</span>
        <nav>
          <Link href="/ledger">Ledger</Link>
          <Link href="/concierge" className="on">Concierge</Link>
        </nav>
      </header>
      <main className="hg-main narrow">
        <p className="hg-eyebrow">THE PRIVATE CONCIERGE</p>
        <h1 className="hg-title">How may we be of service?</h1>
        <p className="hg-lede">A yacht for the summer, a flight tonight, a villa for the season. Tell us, in your own words.</p>
        <ConciergeChat />
      </main>
    </div>
  );
}
