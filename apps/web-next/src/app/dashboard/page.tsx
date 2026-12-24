"use client";

import { useMemo, useState } from "react";
import { PageHead } from "@/components/PageHead";
import { MonthlyChart, RegionBars, StatusDonut } from "@/components/dashboard/Charts";
import { StatusPill } from "@/components/StatusPill";
import { lateDays, todayISO } from "@/lib/domain";
import { computeFleet, computeMetrics } from "@/lib/metrics";
import { TRUCK_COLOR, TRUCK_STATUSES } from "@/lib/fleet";
import { useFleet } from "@/lib/useFleet";
import { useShipments } from "@/lib/useShipments";
import Link from "next/link";
import { LoadError, ReadOnlyBanner } from "@/components/Status";

type TypeFilter = "All" | "Import" | "Export";
const when = (t: string) => {
  const d = new Date(t);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
};

export default function DashboardPage() {
  const s = useShipments();
  const fleet = useFleet();
  const [type, setType] = useState<TypeFilter>("All");
  const today = useMemo(() => todayISO(), []);
  const m = useMemo(() => computeMetrics(s.rows, today, type), [s.rows, today, type]);
  const fs = useMemo(() => computeFleet(fleet.trucks), [fleet.trucks]);
  const hasDemo = s.rows.some((r) => r.ref.startsWith("DEMO-"));

  const kpis: Array<[string, string | number, string]> = [
    ["Total shipments", m.total, `All statuses, ${type === "All" ? "imports and exports" : type.toLowerCase() + "s"}`],
    ["Imports", m.imports, m.total ? `${Math.round((m.imports / m.total) * 100)}% of total` : ""],
    ["Exports", m.exports, m.total ? `${Math.round((m.exports / m.total) * 100)}% of total` : ""],
    ["Active", m.active, m.active ? `${m.status["In transit"]} in transit` : "Not yet delivered"],
    ["Delivered", m.delivered, `${m.deliveredOnTime} on time, ${m.deliveredLate} late`],
    ["Delayed", m.delayed, m.delayed ? "Open and past ETA" : "None past ETA"],
    ["Held", m.held, m.held ? "Needs a decision" : "None held"],
    ["Needs a truck", m.noTruck, m.noTruck ? "Open shipments with no vehicle" : "All have a vehicle"],
    ["Fleet utilisation", fs.utilisationPct == null ? "—" : `${fs.utilisationPct}%`, fs.total ? `${fs.inUse} in use of ${fs.total} trucks` : "No trucks yet"],
    ["On-time delivery", m.ontimePct == null ? "—" : `${m.ontimePct}%`, m.delivered ? `${m.deliveredOnTime} of ${m.delivered} delivered` : "No deliveries yet"],
  ];

  return (
    <>
      <PageHead eyebrow="Dashboard" title="Operations at a glance" intro={s.mode === "demo" ? "Every figure is calculated from your shipments in this browser." : "Every figure is calculated from the shipments and fleet on the Portline server."}>
        <div className="flex gap-2" role="group" aria-label="Show">
          {(["All", "Import", "Export"] as const).map((t) => (
            <button key={t} type="button" className="pill-btn" aria-pressed={type === t} onClick={() => setType(t)}>
              {t === "All" ? "All shipments" : `${t}s`}
            </button>
          ))}
        </div>
      </PageHead>

      <ReadOnlyBanner />
      {s.error ? (
        <LoadError message={s.error} onRetry={s.retry} />
      ) : s.loading ? (
        <p className="box text-sm text-muted" role="status">Loading dashboard…</p>
      ) : m.total === 0 ? (
        <div className="box text-center">
          <h2 className="text-lg font-bold">No shipments yet</h2>
          <p className="mt-2 text-sm text-muted">Import a file or add the sample data to see the dashboard.</p>
          <Link href="/shipments/" className="pill-solid mt-4">Go to Shipments</Link>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {kpis.map(([label, value, sub]) => (
              <div key={label} className="box !p-4">
                <span className="text-[13.5px] text-muted">{label}</span>
                <b className="mt-1 block font-display text-[30px] leading-none">{value}</b>
                <small className="mt-2 block text-[12.5px] text-muted">{sub}</small>
              </div>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
            <section className="box" aria-labelledby="mo-h">
              <h2 id="mo-h" className="mb-3 text-base font-bold">Imports and exports by month</h2>
              <MonthlyChart m={m} />
            </section>
            <section className="box" aria-labelledby="st-h">
              <h2 id="st-h" className="mb-3 text-base font-bold">Shipments by status</h2>
              <StatusDonut m={m} />
            </section>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <section className="box" aria-labelledby="rg-h">
              <h2 id="rg-h" className="mb-4 text-base font-bold">Regional performance</h2>
              <RegionBars m={m} />
            </section>
            <section className="box" aria-labelledby="at-h">
              <h2 id="at-h" className="mb-3 text-base font-bold">Needs attention</h2>
              {m.attention.length ? (
                <ul className="divide-y divide-line text-sm">
                  {m.attention.map((o) => {
                    const d = lateDays(o, today);
                    return (
                      <li key={o.ref} className="flex items-center justify-between gap-3 py-2.5">
                        <span><b>{o.ref}</b> <span className="text-muted">{o.cust}</span></span>
                        {o.status === "Held" ? <StatusPill status="Held" /> : <b className="tag tag-warn">{d} day{d > 1 ? "s" : ""} late</b>}
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="text-sm text-muted">Nothing is held or past its ETA.</p>
              )}
            </section>
            <section className="box" aria-labelledby="ac-h">
              <h2 id="ac-h" className="mb-3 text-base font-bold">Recent activity</h2>
              {m.activity.length ? (
                <ul className="divide-y divide-line text-sm">
                  {m.activity.map((a, i) => (
                    <li key={`${a.ref}-${a.t}-${i}`} className="flex items-center justify-between gap-3 py-2.5">
                      <span><b>{a.ref}</b> <span className="text-muted">{a.e}</span></span>
                      <small className="whitespace-nowrap text-muted">{when(a.t)}</small>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted">No shipment activity recorded yet.</p>
              )}
            </section>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <section className="box" aria-labelledby="pf-h">
              <h2 id="pf-h" className="mb-3 text-base font-bold">Delivery performance</h2>
              {m.delivered ? (
                <>
                  <p className="font-display text-3xl font-extrabold">{m.ontimePct}% <span className="font-sans text-sm font-normal text-muted">delivered on time</span></p>
                  <div className="mt-3 flex h-3 overflow-hidden rounded-full" role="img" aria-label={`${m.deliveredOnTime} delivered on time, ${m.deliveredLate} late`}>
                    <i style={{ flex: m.deliveredOnTime || 0, background: "#2fbf6a" }} />
                    {m.deliveredLate > 0 && <i style={{ flex: m.deliveredLate, background: "#f2b61b" }} />}
                  </div>
                  <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
                    {([["Delivered", m.delivered], ["Average delay when late", m.deliveredLate ? `${m.avgDelay} day${m.avgDelay === 1 ? "" : "s"}` : "None"], ["Still open", m.openCount], ["Open and past ETA", m.openLate]] as const).map(([k, v]) => (
                      <div key={k} className="rounded-xl border border-line px-4 py-3"><dd className="text-xl font-bold">{v}</dd><dt className="text-[13px] text-muted">{k}</dt></div>
                    ))}
                  </dl>
                </>
              ) : (
                <p className="text-sm text-muted">No deliveries yet, so there is no delivery performance to show.</p>
              )}
            </section>
            <section className="box" aria-labelledby="ex-h">
              <h2 id="ex-h" className="mb-3 text-base font-bold">Operational exceptions</h2>
              {m.exceptions.length ? (
                <ul className="space-y-3 text-sm">
                  {m.exceptions.map((e) => (
                    <li key={e.label} className="grid grid-cols-[minmax(150px,1fr)_2fr_32px] items-center gap-3">
                      <span>{e.label}</span>
                      <i className="h-2 rounded-full bg-accent" style={{ width: `${Math.max(6, (e.n / m.exceptions[0]!.n) * 100)}%` }} />
                      <b className="text-right">{e.n}</b>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted">No operational exceptions in the current data.</p>
              )}
            </section>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <section className="box" aria-labelledby="fu-h">
              <h2 id="fu-h" className="mb-3 text-base font-bold">Unit status summary</h2>
              {fs.total ? (
                <>
                  <div className="flex h-3 overflow-hidden rounded-full" role="img" aria-label={`${fs.available} available, ${fs.inUse} in use, ${fs.maintenance} in maintenance`}>
                    {TRUCK_STATUSES.map((k) => {
                      const n = k === "Available" ? fs.available : k === "In use" ? fs.inUse : fs.maintenance;
                      return n > 0 && <i key={k} style={{ flex: n, background: TRUCK_COLOR[k] }} />;
                    })}
                  </div>
                  <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                    {([["Total fleet", fs.total, "var(--ink)"], ["Available", fs.available, TRUCK_COLOR.Available], ["In use", fs.inUse, TRUCK_COLOR["In use"]], ["In maintenance", fs.maintenance, TRUCK_COLOR.Maintenance]] as const).map(([k, v, c]) => (
                      <div key={k} className="rounded-xl border border-line px-4 py-3"><dd className="text-xl font-bold" style={{ color: c }}>{v}</dd><dt className="text-[13px] text-muted">{k}</dt></div>
                    ))}
                  </dl>
                </>
              ) : (
                <p className="text-sm text-muted">{fleet.loading ? "Loading fleet…" : "No vehicles yet."}</p>
              )}
              <Link href="/fleet/" className="mt-4 inline-block text-[13px] text-accentink underline">Open fleet</Link>
            </section>
            <section className="box" aria-labelledby="mt-h">
              <h2 id="mt-h" className="mb-3 text-base font-bold">Vehicles in maintenance</h2>
              <p className="font-display text-3xl font-extrabold">{fs.maintenance} <span className="font-sans text-sm font-normal text-muted">of {fs.total} vehicle{fs.total === 1 ? "" : "s"}</span></p>
              {fs.inMaintenance.length ? (
                <ul className="mt-3 divide-y divide-line text-sm">
                  {fs.inMaintenance.map((x) => <li key={x.name} className="flex justify-between gap-3 py-2.5"><b>{x.name}</b><span className="text-muted">{x.why}</span></li>)}
                </ul>
              ) : (
                <p className="mt-3 text-sm text-muted">No vehicles in maintenance.</p>
              )}
            </section>
          </div>

          <p className="text-[13px] text-muted">
            Every figure is calculated from your shipments and fleet.{" "}
            {s.mode === "demo" && !hasDemo && <button type="button" className="underline hover:text-ink" onClick={s.addDemo}>Add 24 demo shipments (past 6 months)</button>}
            {s.mode === "demo" && !hasDemo && " to see the charts with more data."}
          </p>
        </div>
      )}
    </>
  );
}
