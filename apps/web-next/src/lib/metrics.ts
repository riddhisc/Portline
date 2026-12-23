import { PORTS, REGIONS, lateDays } from "./domain";
import type { Truck } from "./fleet";
import { STATUSES, type Shipment, type Status } from "./types";

export type DeliveryClass = "ontime" | "late" | "open" | "overdue";
export function classify(o: Shipment, today: string): DeliveryClass {
  if (o.status === "Delivered") return o.delay > 0 ? "late" : "ontime";
  return o.status === "Held" || lateDays(o, today) > 0 ? "overdue" : "open";
}

export interface RegionStat {
  region: string;
  ontime: number;
  late: number;
  open: number;
  overdue: number;
  n: number;
}
export interface MonthStat {
  key: string;
  label: string;
  imports: number;
  exports: number;
}
export interface ActivityItem {
  t: string;
  e: string;
  ref: string;
}
export interface Metrics {
  total: number;
  imports: number;
  exports: number;
  active: number;
  delivered: number;
  delayed: number;
  held: number;
  ontimePct: number | null;
  deliveredOnTime: number;
  deliveredLate: number;
  status: Record<Status, number>;
  monthly: MonthStat[];
  regions: RegionStat[];
  attention: Shipment[];
  activity: ActivityItem[];
  exceptions: Array<{ label: string; n: number }>;
  avgDelay: number;
  openCount: number;
  openLate: number;
  noTruck: number;
}

export interface FleetStats {
  total: number;
  available: number;
  inUse: number;
  maintenance: number;
  /** share of in-service trucks that are in use, or null when there are none */
  utilisationPct: number | null;
  inMaintenance: Array<{ name: string; why: string }>;
}

export function computeFleet(trucks: Truck[]): FleetStats {
  const maintenance = trucks.filter((t) => t.status === "Maintenance");
  const inUse = trucks.filter((t) => t.status === "In use").length;
  const inService = trucks.length - maintenance.length;
  return {
    total: trucks.length,
    available: trucks.filter((t) => t.status === "Available").length,
    inUse,
    maintenance: maintenance.length,
    utilisationPct: inService > 0 ? Math.round((inUse / inService) * 100) : null,
    inMaintenance: maintenance.slice(0, 6).map((t) => ({ name: t.name, why: t.maint.find((x) => x.status === "In progress")?.type ?? "In maintenance" })),
  };
}

const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function computeMetrics(all: Shipment[], today: string, filter: "All" | "Import" | "Export" = "All"): Metrics {
  const R = all.filter((r) => filter === "All" || r.type === filter);
  const status = Object.fromEntries(STATUSES.map((s) => [s, 0])) as Record<Status, number>;
  const regionMap = new Map<string, RegionStat>(
    REGIONS.map((r) => [r, { region: r, ontime: 0, late: 0, open: 0, overdue: 0, n: 0 }]),
  );
  const base = new Date(`${today}T00:00:00`);
  const monthly: MonthStat[] = [];
  const byKey = new Map<string, MonthStat>();
  for (let k = 5; k >= 0; k--) {
    const d = new Date(base.getFullYear(), base.getMonth() - k, 1);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    const e: MonthStat = {
      key,
      label: MONTH[d.getMonth()]! + (d.getMonth() === 0 || k === 5 ? ` ${String(d.getFullYear()).slice(2)}` : ""),
      imports: 0,
      exports: 0,
    };
    monthly.push(e);
    byKey.set(key, e);
  }
  let imports = 0, exports = 0, delivered = 0, active = 0, held = 0, delayed = 0, ok = 0, late = 0, noTruck = 0, noEta = 0, flagged = 0;
  for (const o of R) {
    if (o.type === "Import") imports++;
    else exports++;
    if (o.status === "Delivered") {
      delivered++;
      if (o.delay > 0) late++;
      else ok++;
    } else {
      active++;
      if (!o.truckId) noTruck++;
      if (!o.eta) noEta++;
    }
    if (o.status === "Held") held++;
    if (o.status !== "Delivered" && lateDays(o, today) > 0) delayed++;
    if (o.flags.length) flagged++;
    status[o.status]++;
    const g = regionMap.get(o.region ?? "Unassigned") ?? regionMap.get("Unassigned")!;
    g[classify(o, today)]++;
    g.n++;
    const m = o.eta ? byKey.get(o.eta.slice(0, 7)) : undefined;
    if (m) {
      if (o.type === "Import") m.imports++;
      else m.exports++;
    }
  }
  const attention = R.filter((o) => o.status === "Held" || (o.status !== "Delivered" && lateDays(o, today) > 0))
    .sort((a, b) => Number(b.status === "Held") - Number(a.status === "Held") || lateDays(b, today) - lateDays(a, today))
    .slice(0, 6);
  const activity: ActivityItem[] = [];
  for (const o of R) for (const h of o.history) if (h?.t && h.e) activity.push({ t: h.t, e: h.e, ref: o.ref });
  activity.sort((a, b) => (a.t < b.t ? 1 : a.t > b.t ? -1 : 0));
  const lateRows = R.filter((r) => r.status === "Delivered" && r.delay > 0);
  const open = R.filter((r) => r.status !== "Delivered");
  const exceptions = [
    { label: "Held", n: held },
    { label: "Past ETA", n: delayed },
    { label: "No truck assigned", n: noTruck },
    { label: "No ETA date", n: noEta },
    { label: "Missing data (HS code, port or date)", n: flagged },
    { label: "Delivered late", n: late },
  ]
    .filter((e) => e.n > 0)
    .sort((a, b) => b.n - a.n)
    .slice(0, 5);
  return {
    total: R.length, imports, exports, active, delivered, delayed, held,
    ontimePct: delivered ? Math.round((ok / delivered) * 100) : null,
    deliveredOnTime: ok,
    deliveredLate: late,
    status,
    monthly,
    regions: [...regionMap.values()].filter((g) => g.n || g.region !== "Unassigned"),
    attention,
    activity: activity.slice(0, 6),
    exceptions,
    avgDelay: lateRows.length ? Math.round((lateRows.reduce((a, r) => a + r.delay, 0) / lateRows.length) * 10) / 10 : 0,
    openCount: open.length,
    openLate: open.filter((r) => lateDays(r, today) > 0).length,
    noTruck,
  };
}
export { PORTS };

/* ---------- Impact page ---------- */
export interface Corridor {
  route: string;
  total: number;
  delivered: number;
  /** average days late across delivered jobs, null when none delivered */
  avgDelay: number | null;
}
export interface Impact {
  total: number;
  delivered: number;
  ontimePct: number | null;
  utilisationPct: number | null;
  corridors: Corridor[];
  fleet: { total: number; assigned: number; available: number; maintenance: number };
}

export function computeImpact(rows: Shipment[], trucks: Truck[]): Impact {
  const done = rows.filter((r) => r.status === "Delivered");
  const ontime = done.filter((r) => !(r.delay > 0)).length;
  const working = trucks.filter((t) => t.status !== "Maintenance");
  const assigned = trucks.filter((t) => t.status === "In use" || t.assign);
  const map = new Map<string, { total: number; delivered: number; delay: number }>();
  rows.forEach((r) => {
    const key = `${r.origin || "Unknown"} → ${r.dest || "Unknown"}`;
    const c = map.get(key) ?? { total: 0, delivered: 0, delay: 0 };
    c.total++;
    if (r.status === "Delivered") {
      c.delivered++;
      c.delay += r.delay || 0;
    }
    map.set(key, c);
  });
  const corridors = [...map.entries()]
    .map(([route, c]) => ({ route, total: c.total, delivered: c.delivered, avgDelay: c.delivered ? c.delay / c.delivered : null }))
    .sort((a, b) => b.total - a.total || a.route.localeCompare(b.route));
  return {
    total: rows.length,
    delivered: done.length,
    ontimePct: done.length ? Math.round((ontime / done.length) * 100) : null,
    utilisationPct: working.length ? Math.round((assigned.length / working.length) * 100) : null,
    corridors,
    fleet: {
      total: trucks.length,
      assigned: assigned.length,
      available: trucks.filter((t) => t.status === "Available" && !t.assign).length,
      maintenance: trucks.filter((t) => t.status === "Maintenance").length,
    },
  };
}
