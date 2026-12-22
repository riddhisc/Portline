"use client";

import { REGIONS } from "@/lib/domain";
import { STATUSES } from "@/lib/types";

export interface Filters {
  q: string;
  type: "All" | "Import" | "Export";
  status: "All" | (typeof STATUSES)[number];
  region: string;
  attention: boolean;
}
export const NO_FILTERS: Filters = { q: "", type: "All", status: "All", region: "All", attention: false };

export function ShipmentFilters({ f, onChange }: { f: Filters; onChange: (n: Filters) => void }) {
  const set = <K extends keyof Filters>(k: K, v: Filters[K]) => onChange({ ...f, [k]: v });
  return (
    <section className="box flex flex-col gap-4" aria-label="Filter shipments">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-[200px] flex-[1_1_280px]">
          <label htmlFor="shq" className="sr-only">Search shipments</label>
          <svg viewBox="0 0 24 24" className="pointer-events-none absolute left-3 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-muted" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-3.5-3.5" />
          </svg>
          <input
            id="shq"
            type="search"
            value={f.q}
            onChange={(e) => set("q", e.target.value)}
            placeholder="Search ID, customer, cargo, port or route"
            autoComplete="off"
            className="w-full rounded-full border border-line bg-card py-2.5 pl-10 pr-4 text-sm text-ink placeholder:text-muted"
          />
        </div>
        <div>
          <label htmlFor="shg" className="sr-only">Region</label>
          <select id="shg" value={f.region} onChange={(e) => set("region", e.target.value)} className="min-w-[150px] rounded-full border border-line bg-card px-4 py-2.5 text-sm text-ink">
            <option value="All">All regions</option>
            {REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </div>
        <button type="button" className="pill-btn" aria-pressed={f.attention} onClick={() => set("attention", !f.attention)}>Needs attention only</button>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex gap-0.5 rounded-full border border-line p-[3px]" role="group" aria-label="Type">
          {(["All", "Import", "Export"] as const).map((t) => (
            <button key={t} type="button" className="pill-btn !border-0 !px-4 !py-1.5" aria-pressed={f.type === t} onClick={() => set("type", t)}>{t}</button>
          ))}
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Status">
          {(["All", ...STATUSES] as const).map((s) => (
            <button key={s} type="button" className="pill-btn" aria-pressed={f.status === s} onClick={() => set("status", s)}>{s === "All" ? "Any status" : s}</button>
          ))}
        </div>
      </div>
    </section>
  );
}
