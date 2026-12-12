import Script from "next/script";

import Bar from "../components/Bar";
import { apiGetOrNull, House } from "../lib/api";

export const dynamic = "force-dynamic";
export const metadata = { title: "Concierge preview · Haygon & Co." };

export default async function ConciergePreview() {
  const house = await apiGetOrNull<House>("/houses/me");
  return (
    <div className="hg">
      <Bar on="concierge" house={house?.name} />
      <main className="hg-main narrow">
        <p className="hg-eyebrow">PREVIEW</p>
        <h1 className="hg-title">Your concierge, as guests see it</h1>
        {house ? (
          <>
            <p className="hg-lede">Open it from the button below right. Conversations here are real: they appear in your ledger.</p>
            <Script src={house.widget_src} data-house={house.widget_key} strategy="afterInteractive" />
          </>
        ) : (
          <p className="hg-lede">Sign in with a house&apos;s access key to preview its concierge.</p>
        )}
      </main>
    </div>
  );
}
