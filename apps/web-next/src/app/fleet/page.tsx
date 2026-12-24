"use client";

import { useEffect, useMemo, useState } from "react";
import { PageHead } from "@/components/PageHead";
import { TruckDialog } from "@/components/TruckDialog";
import { TruckStatusPill } from "@/components/TruckStatus";
import { CATS, TRUCK_STATUSES, truckPicture, type TruckStatus } from "@/lib/fleet";
import { REGIONS } from "@/lib/domain";
import { computeFleet } from "@/lib/metrics";
import { LoadError, ReadOnlyBanner } from "@/components/Status";
import { useFleet } from "@/lib/useFleet";
import { useShipments } from "@/lib/useShipments";

const STEP = 24;

export default function FleetPage() {
  const fleet = useFleet();
  const ship = useShipments();
  const [cat, setCat] = useState<string>("All");
  const [st, setSt] = useState<"All" | TruckStatus>("All");
  const [region, setRegion] = useState("All");
  const [openId, setOpenId] = useState<string | null>(null);
  const [limit, setLimit] = useState(STEP);
  useEffect(() => setLimit(STEP), [cat, st, region]);
  const stats = useMemo(() => computeFleet(fleet.trucks), [fleet.trucks]);
  const list = fleet.trucks.filter((t) => (cat === "All" || t.cat === cat) && (st === "All" || t.status === st) && (region === "All" || t.region === region));
  const kpis: Array<[string, string | number]> = [
    ["Total vehicles", stats.total], ["Available", stats.available], ["In use", stats.inUse], ["In maintenance", stats.maintenance],
    ["Utilisation", stats.utilisationPct == null ? "—" : `${stats.utilisationPct}%`],
  ];
  return (
    <>
      <PageHead eyebrow="Fleet" title="Every vehicle, one clear view" intro="See which trucks are free, on a job or in the workshop. Open a vehicle to set its driver, assign a shipment or log maintenance." />
      <ReadOnlyBanner />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {kpis.map(([k, v]) => (
          <div key={k} className="box !p-4"><b className="block font-display text-[28px] leading-none">{v}</b><span className="mt-2 block text-[13.5px] text-muted">{k}</span></div>
        ))}
      </div>
      <section className="box mt-3 flex flex-col gap-4" aria-label="Filter vehicles">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Vehicle type">
          {["All", ...CATS].map((c) => <button key={c} type="button" className="pill-btn" aria-pressed={cat === c} onClick={() => setCat(c)}>{c === "All" ? "All types" : c}</button>)}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Status">
            {(["All", ...TRUCK_STATUSES] as const).map((s) => <button key={s} type="button" className="pill-btn" aria-pressed={st === s} onClick={() => setSt(s)}>{s === "All" ? "Any status" : s}</button>)}
          </div>
          <div className="ml-auto">
            <label htmlFor="fl-region" className="sr-only">Region</label>
            <select id="fl-region" value={region} onChange={(e) => setRegion(e.target.value)} className="min-w-[150px] rounded-full border border-line bg-card px-4 py-2.5 text-sm text-ink">
              <option value="All">All regions</option>
              {REGIONS.filter((r) => r !== "Unassigned").map((r) => <option key={r}>{r}</option>)}
            </select>
          </div>
        </div>
      </section>
      {fleet.error ? (
        <div className="mt-3"><LoadError message={fleet.error} onRetry={fleet.retry} /></div>
      ) : fleet.loading ? (
        <p className="box mt-3 text-sm text-muted" role="status">Loading fleet…</p>
      ) : list.length === 0 ? (
        <p className="box mt-3 text-sm text-muted">No vehicles match these filters.</p>
      ) : (
        <ul className="mt-3 grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr))]">
          {list.slice(0, limit).map((t) => (
            <li key={t.id}>
              <button type="button" onClick={() => setOpenId(t.id)} aria-label={`Open ${t.name}`} className="box block h-full w-full overflow-hidden !p-0 text-left transition-colors hover:border-accent">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={t.src ?? truckPicture("#5de68f", t.cat)} alt="" className="h-[120px] w-full bg-bg object-contain p-2" />
                <div className="p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div><b className="block text-[15px]">{t.name}</b><span className="text-[13px] text-muted">{t.cat} · {t.cap}</span></div>
                    <TruckStatusPill status={t.status} />
                  </div>
                  <p className="mt-3 text-[13px] text-muted">{t.region}</p>
                  <p className="mt-1 text-[13px]">Driver: {t.driver.name || <span className="text-muted">not set</span>}</p>
                  {t.job && <p className="mt-1 text-[13px] text-muted">{t.job}</p>}
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
      {list.length > limit && (
        <div className="mt-4 flex flex-wrap items-center justify-center gap-3 text-[13px] text-muted">
          <span role="status" aria-live="polite">Showing {limit} of {list.length} vehicles</span>
          <button type="button" className="pill-btn" onClick={() => setLimit(limit + STEP)}>Show {Math.min(STEP, list.length - limit)} more</button>
        </div>
      )}
      {openId && <TruckDialog id={openId} fleet={fleet} shipments={ship.rows} onClose={() => setOpenId(null)} />}
    </>
  );
}
