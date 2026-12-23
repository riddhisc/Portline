import { PORTS, addDays } from "./domain";
import type { Shipment, Status } from "./types";

export const CATS = ["Container truck", "Box truck", "Flatbed", "Refrigerated", "Tanker", "Van"] as const;
export type Category = (typeof CATS)[number];
export const TRUCK_STATUSES = ["Available", "In use", "Maintenance"] as const;
export type TruckStatus = (typeof TRUCK_STATUSES)[number];
export const TRUCK_COLOR: Record<TruckStatus, string> = { "In use": "#f2b61b", Available: "#2fbf6a", Maintenance: "#f26a1b" };
export const MAINT_TYPES = ["Routine service", "Repair", "Inspection", "Tyres"] as const;
export const MAINT_STATUSES = ["Scheduled", "In progress", "Done"] as const;
export type MaintStatus = (typeof MAINT_STATUSES)[number];

export interface Maint {
  id: string;
  date: string;
  type: string;
  status: MaintStatus;
  notes: string;
  cost: string;
}
/** Same shape the current Portline app keeps in the "portline-trucks" browser database. */
export interface Truck {
  id: string;
  name: string;
  cat: string;
  cap: string;
  make?: string;
  status: TruckStatus;
  region: string;
  job: string;
  src?: string;
  kind?: string;
  v2?: number;
  sample?: number;
  log: Array<{ t: string; e: string }>;
  maint: Maint[];
  driver: { name: string; phone: string; license: string; user_id?: string | null };
  assign: { ref: string; at: string } | null;
  [extra: string]: unknown;
}

/* ---------- vehicle pictures (same line drawings as the current app) ---------- */
const BODY: Record<string, string> = {
  "Container truck": '<rect x="12" y="34" width="192" height="52" rx="2"/><path d="M36 34v52M60 34v52M84 34v52M108 34v52M132 34v52M156 34v52M180 34v52" stroke-opacity=".3"/>',
  "Box truck": '<rect x="12" y="32" width="142" height="54" rx="3"/><path d="M134 40v38" stroke-opacity=".4"/>',
  Flatbed: '<rect x="12" y="76" width="196" height="10" rx="2"/><rect x="36" y="50" width="62" height="26" rx="2"/><rect x="106" y="56" width="62" height="20" rx="2"/>',
  Refrigerated: '<rect x="12" y="32" width="192" height="54" rx="3"/><rect x="190" y="38" width="10" height="22" rx="2" stroke-opacity=".4"/>',
  Tanker: '<rect x="12" y="38" width="194" height="46" rx="23"/><path d="M96 38v-6h14v6" />',
  Van: '<path d="M12 86V46q0-12 12-12h98q12 0 20 14l14 20v18z"/><path d="M128 40h14l12 16h-26z" stroke-opacity=".5"/>',
};
export function truckPicture(color: string, cat: string): string {
  const b = BODY[cat] ?? BODY["Container truck"]!;
  const cab =
    cat === "Van"
      ? ""
      : '<path d="M210 86V52q0-10 10-10h14q9 0 14 10l9 16v18z"/><path d="M224 50h12l8 13h-20z" stroke-opacity=".5"/>';
  const wheels = (cat === "Van" ? [44, 100, 150] : [44, 84, 236])
    .map((x) => `<circle cx="${x}" cy="96" r="10"/><circle cx="${x}" cy="96" r="3.5" stroke-opacity=".5"/>`)
    .join("");
  return (
    "data:image/svg+xml;utf8," +
    encodeURIComponent(
      `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 120"><path d="M4 107h272" stroke="#5de68f" stroke-opacity=".2"/><g stroke="#5de68f" stroke-opacity=".85" stroke-width="1.4" fill="${color}" fill-opacity=".14" stroke-linejoin="round">${b}${cab}${wheels}</g></svg>`,
    )
  );
}

type SampleRow = [string, string, string, string, string, TruckStatus, string, string];
const SAMPLE_ROWS: SampleRow[] = [
  ["Haul-X 40", "Container truck", "28 t", "#3d5afe", "Tata Prima", "In use", "Mumbai / JNPT", "JNPT to Pune, 12 containers"],
  ["CityBox 12", "Box truck", "6 t", "#5de68f", "Eicher Pro", "Available", "Mumbai / JNPT", ""],
  ["LongBed 24", "Flatbed", "22 t", "#f26a1b", "Ashok Leyland", "In use", "Gujarat / Mundra", "Mundra to Ahmedabad, steel coils"],
  ["ColdLine R7", "Refrigerated", "12 t", "#3d9ad1", "Mahindra Blazo", "Available", "Chennai", ""],
  ["FluidMax 30", "Tanker", "26 t", "#d5d8dc", "BharatBenz", "Maintenance", "Delhi NCR", "Service until Friday"],
  ["QuickVan 3", "Van", "1.5 t", "#5de68f", "Tata Ace", "In use", "Delhi NCR", "Last mile, Gurugram"],
  ["ReeferPro 9", "Refrigerated", "9 t", "#3d9ad1", "Tata Signa", "Available", "Kolkata", ""],
  ["BoxMax 18", "Box truck", "8 t", "#5de68f", "Eicher Pro", "Available", "Gujarat / Mundra", ""],
];
const SAMPLE_DRIVERS: Record<string, [string, string, string]> = {
  "Haul-X 40": ["Ramesh Patil", "+91 98200 11001", "MH-0120230001"],
  "LongBed 24": ["Imran Khan", "+91 98200 11002", "GJ-0120220007"],
  "QuickVan 3": ["Sunita Rao", "+91 98200 11003", "DL-0120210015"],
};

export function sampleTrucks(nowIso: string): Truck[] {
  return SAMPLE_ROWS.map((a, i) => {
    const d = SAMPLE_DRIVERS[a[0]];
    return {
      id: `s${i}`, name: a[0], cat: a[1], cap: a[2], kind: "img", v2: 1, src: truckPicture(a[3], a[1]),
      make: a[4], status: a[5], region: a[6], job: a[7], sample: 1,
      log: [{ t: nowIso, e: "Added to fleet" }],
      maint: [],
      driver: d ? { name: d[0], phone: d[1], license: d[2] } : { name: "", phone: "", license: "" },
      assign: null,
    };
  });
}

/** Fills in fields older saved records may not have. */
export function migrateTruck(t: Truck, nowIso: string): Truck {
  const out: Truck = { ...t };
  if (!out.log?.length) out.log = [{ t: nowIso, e: "Added to fleet" }];
  if (!out.maint) out.maint = [];
  if (!out.driver) out.driver = { name: "", phone: "", license: "" };
  if (out.assign === undefined) out.assign = null;
  return out;
}

/* ---------- capacity, type and region rules (mirror the API) ---------- */
const TYPE_ALIAS: Record<string, string> = {
  container: "Container truck", "container lorry": "Container truck", box: "Box truck", "closed body": "Box truck",
  "flat bed": "Flatbed", "flatbed truck": "Flatbed", reefer: "Refrigerated", "refrigerated truck": "Refrigerated", "tanker truck": "Tanker",
};
export function canonicalType(v: string): string {
  const s = String(v || "").replace(/\s+/g, " ").trim();
  const l = s.toLowerCase();
  if (TYPE_ALIAS[l]) return TYPE_ALIAS[l]!;
  return CATS.find((c) => c.toLowerCase() === l) ?? s;
}
/** Rated capacity in tonnes, or null when unreadable. A bare number means tonnes. */
export function capacityTonnes(x: string): number | null {
  const m = /^\s*(\d+(?:\.\d+)?)\s*(t|tn|tonne|tonnes|ton|tons|kg)?\s*$/i.exec(x || "");
  if (!m) return null;
  return +m[1]! / ((m[2] ?? "t").toLowerCase() === "kg" ? 1000 : 1);
}
/** Load weight in kg, or null when unreadable. A bare number means kg. */
export function weightKg(x: string | number): number | null {
  const m = /^\s*(\d+(?:\.\d+)*)\s*(kg|kgs|t|tonne|tonnes)?\s*$/i.exec(String(x ?? "").replace(/,/g, ""));
  if (!m) return null;
  return +m[1]! * (/^t/i.test(m[2] ?? "") ? 1000 : 1);
}

export interface FitProblem {
  code: "type" | "cap" | "region";
  msg: string;
}
export const MIN_REASON = 10;
/** Null means the truck can take the shipment. A written reason (10+ characters) overrides only the region rule. */
export function fits(sh: Shipment, t: Truck, why?: string): FitProblem | null {
  if (sh.truckType && canonicalType(sh.truckType) !== canonicalType(t.cat))
    return { code: "type", msg: `${t.name} is a ${t.cat}; ${sh.ref} needs a ${sh.truckType}.` };
  if (String(sh.weight ?? "").trim()) {
    const c = capacityTonnes(t.cap);
    const w = weightKg(sh.weight);
    if (c == null || w == null) return { code: "cap", msg: "Capacity or weight could not be read, so the load cannot be checked." };
    if (w > c * 1000) return { code: "cap", msg: `${sh.ref} weighs ${w} kg but ${t.name} carries ${c} t.` };
  }
  if (sh.region && t.region !== sh.region && !(why && why.trim().length >= MIN_REASON))
    return { code: "region", msg: `${t.name} operates in ${t.region}; ${sh.ref} is in ${sh.region}. An admin or ops user can override with a written reason.` };
  return null;
}

/* ---------- operations: pure functions, each returns a new state ---------- */
export interface OpState {
  trucks: Truck[];
  shipments: Shipment[];
}
export interface OpResult {
  ok: boolean;
  msg: string;
  code?: string;
  state: OpState;
  /** ids of trucks that changed and must be saved */
  touched: string[];
}
const clone = <T,>(x: T): T => structuredClone(x);
const fail = (s: OpState, msg: string, code?: string): OpResult => ({ ok: false, msg, code, state: s, touched: [] });

function tlog(t: Truck, e: string, now: string) {
  t.log.unshift({ t: now, e });
}
function hist(o: Shipment, e: string, now: string) {
  o.history.unshift({ t: now, e });
}
function freeTruck(t: Truck, why: string, now: string) {
  t.assign = null;
  t.status = "Available";
  t.job = "";
  tlog(t, why, now);
}
function unlink(o: Shipment, why: string, now: string) {
  o.truckId = "";
  o.truckName = "";
  hist(o, why, now);
}

export function assignTruck(s: OpState, ref: string, id: string, force = false, why?: string, now = new Date().toISOString()): OpResult {
  const sh0 = s.shipments.find((r) => r.ref === ref);
  const t0 = s.trucks.find((x) => x.id === id);
  if (!sh0) return fail(s, "Shipment not found.");
  if (!t0) return fail(s, "Truck not found.");
  if (sh0.status === "Delivered") return fail(s, `${ref} is already delivered.`);
  if (t0.status === "Maintenance") return fail(s, `${t0.name} is in maintenance.`);
  if (t0.assign?.ref === ref && sh0.truckId === id) return fail(s, `${t0.name} is already assigned to ${ref}.`);
  if (t0.assign && !force) return fail(s, `${t0.name} is already assigned to ${t0.assign.ref}. Use Reassign.`);
  if (!t0.assign && t0.status !== "Available") return fail(s, `${t0.name} is marked in use for another job. Set it to Available first.`);
  const fr = fits(sh0, t0, why);
  if (fr) return fail(s, fr.msg, fr.code);

  const trucks = clone(s.trucks);
  const shipments = clone(s.shipments);
  const sh = shipments.find((r) => r.ref === ref)!;
  const t = trucks.find((x) => x.id === id)!;
  const touched = new Set<string>([id]);
  if (sh.truckId && sh.truckId !== id) {
    const old = trucks.find((x) => x.id === sh.truckId);
    if (old) {
      freeTruck(old, `Replaced on ${ref} by ${t.name}`, now);
      touched.add(old.id);
    }
  }
  if (t.assign && t.assign.ref !== ref) {
    const other = shipments.find((r) => r.ref === t.assign!.ref);
    if (other) unlink(other, `${t.name} was reassigned to ${ref}`, now);
  }
  t.assign = { ref, at: now };
  t.status = "In use";
  t.job = `${ref} · ${sh.origin} → ${sh.dest}`;
  tlog(t, `Assigned to ${ref} (${sh.cust})`, now);
  sh.truckId = t.id;
  sh.truckName = t.name;
  hist(sh, `Vehicle assigned: ${t.name}${t.driver.name ? ` (driver ${t.driver.name})` : ""}`, now);
  return { ok: true, msg: `${t.name} assigned to ${ref}.`, state: { trucks, shipments }, touched: [...touched] };
}

export function releaseTruck(s: OpState, id: string, why?: string, now = new Date().toISOString()): OpResult {
  const t0 = s.trucks.find((x) => x.id === id);
  if (!t0) return fail(s, "Truck not found.");
  if (!t0.assign) return fail(s, "This truck has no active assignment.");
  const trucks = clone(s.trucks);
  const shipments = clone(s.shipments);
  const t = trucks.find((x) => x.id === id)!;
  const ref = t.assign!.ref;
  freeTruck(t, `Released from ${ref}${why ? ` (${why})` : ""}`, now);
  const sh = shipments.find((r) => r.ref === ref);
  if (sh) unlink(sh, `Vehicle released: ${t.name}${why ? ` (${why})` : ""}`, now);
  return { ok: true, msg: `${t.name} released from ${ref}.`, state: { trucks, shipments }, touched: [id] };
}

/** Releases whatever vehicle a shipment holds. */
export function releaseShipment(s: OpState, ref: string, why?: string, now = new Date().toISOString()): OpResult {
  const sh = s.shipments.find((r) => r.ref === ref);
  const t = sh?.truckId ? s.trucks.find((x) => x.id === sh.truckId) : undefined;
  if (!t) {
    if (sh?.truckId) {
      const shipments = clone(s.shipments);
      unlink(shipments.find((r) => r.ref === ref)!, "Vehicle link cleared", now);
      return { ok: false, msg: "No vehicle assigned.", state: { trucks: s.trucks, shipments }, touched: [] };
    }
    return fail(s, "No vehicle assigned.");
  }
  return releaseTruck(s, t.id, why, now);
}

/** Best free truck for a shipment: right type and region first. Null when none fits. */
export function suggestTruck(s: OpState, ref: string): Truck | null {
  const sh = s.shipments.find((r) => r.ref === ref);
  if (!sh) return null;
  const free = s.trucks.filter((t) => t.status === "Available" && !t.assign && !fits(sh, t));
  free.sort((a, b) => Number(b.region === sh.region) - Number(a.region === sh.region));
  return free[0] ?? null;
}

export function addMaintenance(
  s: OpState,
  id: string,
  r: { date: string; type: string; status: MaintStatus; notes: string; cost: string },
  now = new Date().toISOString(),
): OpResult {
  const t0 = s.trucks.find((x) => x.id === id);
  if (!t0) return fail(s, "Truck not found.");
  const er: string[] = [];
  if (!/^\d{4}-\d\d-\d\d$/.test(r.date)) er.push("Choose a date.");
  if (!(MAINT_TYPES as readonly string[]).includes(r.type)) er.push("Choose a type.");
  if (r.notes.length > 300) er.push("Notes are limited to 300 characters.");
  if (r.cost && !(+r.cost >= 0)) er.push("Cost must be a number, 0 or more.");
  if (r.status === "In progress" && t0.assign) er.push(`Release ${t0.name} from ${t0.assign.ref} before starting maintenance.`);
  if (er.length) return fail(s, er.join(" "));
  const trucks = clone(s.trucks);
  const t = trucks.find((x) => x.id === id)!;
  t.maint.unshift({ id: `m${Date.parse(now) || Date.now()}`, date: r.date, type: r.type, status: r.status, notes: r.notes, cost: r.cost });
  if (r.status === "In progress") t.status = "Maintenance";
  tlog(t, `Maintenance ${r.status.toLowerCase()}: ${r.type} (${r.date})`, now);
  return { ok: true, msg: "Maintenance record added.", state: { trucks, shipments: s.shipments }, touched: [id] };
}

export function setMaintenance(s: OpState, id: string, mid: string, st: MaintStatus, now = new Date().toISOString()): OpResult {
  const t0 = s.trucks.find((x) => x.id === id);
  const m0 = t0?.maint.find((x) => x.id === mid);
  if (!t0 || !m0) return fail(s, "Record not found.");
  if (st === "In progress" && t0.assign) return fail(s, `Release ${t0.name} from ${t0.assign.ref} before starting maintenance.`);
  const trucks = clone(s.trucks);
  const t = trucks.find((x) => x.id === id)!;
  const m = t.maint.find((x) => x.id === mid)!;
  m.status = st;
  if (st === "In progress") t.status = "Maintenance";
  else if (st === "Done" && t.status === "Maintenance" && !t.maint.some((x) => x.status === "In progress")) t.status = "Available";
  tlog(t, `Maintenance ${st.toLowerCase()}: ${m.type}`, now);
  return { ok: true, msg: `Maintenance marked ${st.toLowerCase()}.`, state: { trucks, shipments: s.shipments }, touched: [id] };
}

export function saveDriver(s: OpState, id: string, name: string, phone: string, license: string, now = new Date().toISOString()): OpResult {
  const t0 = s.trucks.find((x) => x.id === id);
  if (!t0) return fail(s, "Truck not found.");
  const er: string[] = [];
  if (name.length > 60) er.push("Driver name is too long.");
  if (phone && !/^[+\d][\d\s()-]{6,19}$/.test(phone)) er.push("Enter a valid phone number.");
  if (license.length > 30) er.push("Licence number is too long.");
  if (er.length) return fail(s, er.join(" "));
  const trucks = clone(s.trucks);
  const t = trucks.find((x) => x.id === id)!;
  if (t.driver.name !== name) tlog(t, `Driver: ${t.driver.name || "none"} → ${name || "none"}`, now);
  t.driver = { name, phone, license };
  return { ok: true, msg: "Driver details saved.", state: { trucks, shipments: s.shipments }, touched: [id] };
}

/* ---------- shipment status and notes ---------- */
const days = (a: string, b: string) => Math.round((new Date(a).getTime() - new Date(b).getTime()) / 864e5);
export const PROGRESS: Status[] = ["Ordered", "Documentation", "Customs", "In transit", "Out for Delivery", "Delivered"];
const AUTO_FLAGS = ["Missing HS code", "Unknown port", "No date", "Invalid date", "Type unclear"];

/** Recomputes region, delay and the data-quality flags after a change. */
export function refreshShipment(o: Shipment): void {
  o.region = PORTS[o.port] ?? null;
  o.delay = o.status === "Delivered" && o.actual && o.eta ? Math.max(0, days(o.actual, o.eta)) : 0;
  const f: string[] = [];
  if (!o.hs) f.push("Missing HS code");
  if (!o.region) f.push("Unknown port");
  if (!o.eta) f.push("No date");
  o.flags = (o.flags ?? []).filter((x) => !AUTO_FLAGS.includes(x) && !f.includes(x)).concat(f);
}

export function setShipmentStatus(s: OpState, ref: string, next: Status, note: string, today: string, now = new Date().toISOString()): OpResult {
  const o0 = s.shipments.find((r) => r.ref === ref);
  if (!o0) return fail(s, "Shipment not found.");
  if (o0.status === next) return fail(s, `The status is already ${next}.`);
  let st: OpState = { trucks: clone(s.trucks), shipments: clone(s.shipments) };
  const touched = new Set<string>();
  const o = st.shipments.find((r) => r.ref === ref)!;
  if (next === "Held" && o.status !== "Held") o.heldFrom = (PROGRESS as string[]).includes(o.status) ? o.status : o.heldFrom;
  if (o.status === "Held" && next !== "Held") o.heldFrom = null;
  if (next === "Delivered" && !o.actual) o.actual = today;
  if (o.status === "Delivered" && next !== "Delivered") o.actual = "";
  hist(o, `Status: ${o.status} → ${next}${note ? ` (${note})` : ""}`, now);
  o.status = next;
  if (next === "Delivered" && o.truckId) {
    const r = releaseShipment(st, ref, "shipment delivered", now);
    st = r.state;
    r.touched.forEach((id) => touched.add(id));
  }
  const final = st.shipments.find((r) => r.ref === ref)!;
  refreshShipment(final);
  return { ok: true, msg: `Status updated to ${next}.`, state: st, touched: [...touched] };
}

export function addNote(s: OpState, ref: string, txt: string, now = new Date().toISOString()): OpResult {
  const t = txt.trim();
  if (!t) return fail(s, "Write a note first.");
  if (t.length > 500) return fail(s, "Notes are limited to 500 characters.");
  if (!s.shipments.some((r) => r.ref === ref)) return fail(s, "Shipment not found.");
  const shipments = clone(s.shipments);
  const o = shipments.find((r) => r.ref === ref)!;
  o.notes.unshift({ t: now, txt: t });
  hist(o, "Note added", now);
  return { ok: true, msg: "Note added.", state: { trucks: s.trucks, shipments }, touched: [] };
}

export const isoNow = () => new Date().toISOString();
export { addDays };

/** Adds one line to a shipment's history without changing anything else. */
export function addHistory(s: OpState, ref: string, text: string, now = new Date().toISOString()): OpResult {
  const o0 = s.shipments.find((r) => r.ref === ref);
  if (!o0) return fail(s, "Shipment not found.");
  const st: OpState = { trucks: s.trucks, shipments: clone(s.shipments) };
  hist(st.shipments.find((r) => r.ref === ref)!, text, now);
  return { ok: true, msg: text, state: st, touched: [] };
}
