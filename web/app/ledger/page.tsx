import Link from "next/link";

import Bar from "../components/Bar";

import { redirect } from "next/navigation";

import { accessKey, apiGet, ClientRow, day, STATUS_LABEL, TIER_LABEL } from "../lib/api";

export const dynamic = "force-dynamic";
export const metadata = { title: "Client ledger · Haygon & Co." };

export default async function Ledger({ searchParams }: { searchParams: Promise<{ q?: string; tier?: string }> }) {
  if (!(await accessKey())) redirect("/login");
  const { q = "", tier = "" } = await searchParams;
  const qs = new URLSearchParams();
  if (q) qs.set("q", q);
  if (tier) qs.set("tier", tier);
  const clients = await apiGet<ClientRow[]>(`/ledger/clients${qs.size ? `?${qs}` : ""}`);
  // The firm's own key sees every house; a house's key sees only its own guests.
  const showHouse = new Set(clients.map((c) => c.house_name)).size > 1;

  return (
    <div className="hg">
      <Bar on="ledger" />

      <main className="hg-main">
        <p className="hg-eyebrow">PRIVATE · FOR THE HOUSE ALONE</p>
        <h1 className="hg-title">The client ledger</h1>
        <p className="hg-lede">Every guest, every preference, every request, kept in one quiet place.</p>

        <form className="hg-search" method="get">
          <input name="q" defaultValue={q} placeholder="Search a name, a city or a preference" aria-label="Search" />
          <select name="tier" defaultValue={tier} aria-label="Standing">
            <option value="">All guests</option>
            <option value="vip">Private</option>
            <option value="repeat">Returning</option>
            <option value="new">New</option>
          </select>
          <button type="submit">Search</button>
        </form>

        {clients.length === 0 ? (
          <p className="hg-empty">No guests yet. The concierge will add each one as they write.</p>
        ) : (
          <table className="hg-table">
            <thead>
              <tr>{showHouse && <th>House</th>}<th>Guest</th><th>Standing</th><th>Current request</th><th>Status</th><th>Broker</th><th>Last word</th></tr>
            </thead>
            <tbody>
              {clients.map((c) => (
                <tr key={c.id}>
                  {showHouse && <td className="hg-muted">{c.house_name}</td>}
                  <td><Link href={`/ledger/${c.id}`} className="hg-name">{c.name ?? "Unnamed guest"}</Link><div className="hg-muted">{c.home_city ?? ""}</div></td>
                  <td><span className={`hg-tier ${c.tier}`}>{TIER_LABEL[c.tier]}</span></td>
                  <td>{c.destination ?? "—"}<div className="hg-muted">{c.dates ?? ""}</div></td>
                  <td>{c.enquiry_status ? STATUS_LABEL[c.enquiry_status] ?? c.enquiry_status : "—"}</td>
                  <td>{c.broker ?? "—"}</td>
                  <td className="hg-muted">{day(c.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </main>
    </div>
  );
}
