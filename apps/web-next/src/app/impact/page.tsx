"use client";

import { useMemo } from "react";
import { PageHead } from "@/components/PageHead";
import { LoadError, ReadOnlyBanner } from "@/components/Status";
import { computeImpact } from "@/lib/metrics";
import { useFleet } from "@/lib/useFleet";
import { useShipments } from "@/lib/useShipments";

export default function ImpactPage() {
  const s = useShipments();
  const fleet = useFleet();
  const m = useMemo(() => computeImpact(s.rows, fleet.trucks), [s.rows, fleet.trucks]);
  const err = s.error || fleet.error;
  const kpis: Array<[string, string | number]> = [
    ["On-time delivery rate", m.ontimePct == null ? "—" : `${m.ontimePct}%`],
    ["Fleet utilisation", m.utilisationPct == null ? "—" : `${m.utilisationPct}%`],
    ["Total shipments handled", m.total],
    ["Completed deliveries", m.delivered],
  ];
  const fl: Array<[string, number, string?]> = [
    ["Total registered fleet", m.fleet.total],
    ["Assigned or in use", m.fleet.assigned, "var(--accent-ink)"],
    ["Available in yard", m.fleet.available],
    ["In maintenance", m.fleet.maintenance, "var(--warn)"],
  ];
  return (
    <>
      <PageHead eyebrow="Impact" title="What the numbers say" intro="Every figure is counted from your shipment and vehicle records. Nothing is estimated and there are no carbon or savings claims." />
      <ReadOnlyBanner />
      {err ? (
        <LoadError message={err} onRetry={() => { s.retry(); fleet.retry(); }} />
      ) : s.loading || fleet.loading ? (
        <p className="box text-sm text-muted" role="status">Loading…</p>
      ) : (
        <div className="flex min-w-0 flex-col gap-3">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {kpis.map(([k, v]) => (
              <div key={k} className="box !p-4"><b className="block font-display text-[28px] leading-none">{v}</b><span className="mt-2 block text-[13.5px] text-muted">{k}</span></div>
            ))}
          </div>
          <div className="grid gap-3 lg:grid-cols-[1.4fr_1fr]">
            <section className="box min-w-0" aria-labelledby="co-h">
              <h2 id="co-h" className="text-base font-bold">Corridors and road leg volumes</h2>
              <p className="mt-1 mb-3 text-sm text-muted">Counted from registered import and export jobs. Average delay is in days, over delivered jobs only.</p>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead><tr>{["Corridor", "Jobs", "Delivered", "Avg delay (days)"].map((h) => <th key={h} className="whitespace-nowrap border-b border-line px-2 py-2 text-[13px] font-medium text-muted">{h}</th>)}</tr></thead>
                  <tbody>
                    {m.corridors.length === 0 ? (
                      <tr><td colSpan={4} className="px-2 py-3 text-muted">No corridor activity recorded yet.</td></tr>
                    ) : (
                      m.corridors.map((c) => (
                        <tr key={c.route}>
                          <td className="border-b border-line px-2 py-2.5 font-semibold">{c.route}</td>
                          <td className="border-b border-line px-2 py-2.5">{c.total}</td>
                          <td className="border-b border-line px-2 py-2.5">{c.delivered}</td>
                          <td className="border-b border-line px-2 py-2.5">{c.avgDelay == null ? "—" : c.avgDelay.toFixed(1)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="box min-w-0" aria-labelledby="fr-h">
              <h2 id="fr-h" className="text-base font-bold">Fleet readiness</h2>
              <p className="mt-1 mb-3 text-sm text-muted">Current status of every registered vehicle.</p>
              <ul className="divide-y divide-line text-sm">
                {fl.map(([k, v, color]) => (
                  <li key={k} className="flex justify-between gap-3 py-2.5"><span className="text-muted">{k}</span><b style={color ? { color } : undefined}>{v} vehicle{v === 1 ? "" : "s"}</b></li>
                ))}
              </ul>
            </section>
          </div>
        </div>
      )}
    </>
  );
}
