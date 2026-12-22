"use client";

import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { STATUS_COLOR } from "@/lib/domain";
import { STATUSES } from "@/lib/types";
import type { Metrics } from "@/lib/metrics";

const tip = { background: "var(--card)", border: "1px solid var(--line)", borderRadius: 10, color: "var(--ink)", fontSize: 13 };

export function MonthlyChart({ m }: { m: Metrics }) {
  const data = m.monthly.map((x) => ({ label: x.label, Imports: x.imports, Exports: x.exports }));
  return (
    <div role="img" aria-label="Imports and exports per month for the last six months" className="h-[260px]">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }} barGap={3}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "var(--muted)", fontSize: 12 }} />
          <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: "var(--muted)", fontSize: 12 }} />
          <Tooltip cursor={{ fill: "var(--line)" }} contentStyle={tip} />
          <Legend iconType="circle" wrapperStyle={{ fontSize: 13, color: "var(--muted)" }} />
          <Bar dataKey="Imports" fill="var(--accent)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="Exports" fill="#3d9ad1" radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function StatusDonut({ m }: { m: Metrics }) {
  const data = STATUSES.map((s) => ({ name: s, value: m.status[s] })).filter((d) => d.value > 0);
  return (
    <div>
      <div role="img" aria-label="Shipments by status" className="relative mx-auto h-[220px] max-w-[260px]">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius="66%" outerRadius="100%" stroke="var(--card)" strokeWidth={2} isAnimationActive={false}>
              {data.map((d) => <Cell key={d.name} fill={STATUS_COLOR[d.name]} />)}
            </Pie>
            <Tooltip contentStyle={tip} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-content-center text-center">
          <b className="font-display text-3xl">{m.total}</b>
          <span className="text-xs text-muted">shipments</span>
        </div>
      </div>
      <ul className="mt-3 flex flex-wrap justify-center gap-x-4 gap-y-1.5 text-[13px] text-muted">
        {STATUSES.map((s) => (
          <li key={s} className="inline-flex items-center gap-1.5">
            <i className="h-2.5 w-2.5 rounded-full" style={{ background: STATUS_COLOR[s] }} />
            {s} {m.status[s]}
          </li>
        ))}
      </ul>
    </div>
  );
}

const SEG = [
  ["ontime", "On time", "#2fbf6a"],
  ["late", "Delivered late", "#f2b61b"],
  ["open", "In progress", "#3d9ad1"],
  ["overdue", "Overdue or held", "#e0600f"],
] as const;

export function RegionBars({ m }: { m: Metrics }) {
  const mx = Math.max(1, ...m.regions.map((r) => r.n));
  return (
    <div>
      <ul className="space-y-3">
        {m.regions.map((g) => {
          const del = g.ontime + g.late;
          return (
            <li key={g.region} className="grid grid-cols-[minmax(110px,150px)_1fr_48px_58px] items-center gap-3 text-sm">
              <span>{g.region}</span>
              <div className="flex h-3 overflow-hidden rounded-full" style={{ width: `${(g.n / mx) * 100}%` }}>
                {SEG.map(([k, label, c]) => g[k] > 0 && <i key={k} title={`${g.region}: ${g[k]} ${label.toLowerCase()}`} style={{ flex: g[k], background: c }} />)}
              </div>
              <b title="Delivered on time">{del ? `${Math.round((g.ontime / del) * 100)}%` : "—"}</b>
              <small className="text-muted">{g.n} total</small>
            </li>
          );
        })}
      </ul>
      <ul className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-muted">
        {SEG.map(([k, label, c]) => <li key={k} className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full" style={{ background: c }} />{label}</li>)}
        <li>Right column: on-time delivery %</li>
      </ul>
    </div>
  );
}
