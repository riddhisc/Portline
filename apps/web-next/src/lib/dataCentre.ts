import { ALIASES, headerKey, normPort, normStatus, normTruck, parseCsv, parseDate, type Field } from "./csv";
import { PORTS } from "./domain";
import { makeShipmentFromImport, type ImportedRow } from "./importRow";
import type { Shipment } from "./types";

export const MAX_BYTES = 15 * 1024 * 1024;
export const MAX_ROWS = 50_000;

/** Columns we understand, in template order. */
export const FIELDS: ReadonlyArray<readonly [Field, string]> = [
  ["ref", "Shipment ID"], ["cust", "Customer"], ["type", "Direction (Import or Export)"], ["origin", "Origin"],
  ["dest", "Destination"], ["port", "Port"], ["cargo", "Goods"], ["hs", "HS code"], ["truck", "Vehicle type"],
  ["eta", "Delivery date"], ["status", "Status"],
];

export interface Table {
  hdr: string[];
  data: string[][];
}
export type ReadResult = { ok: true; table: Table } | { ok: false; message: string };

/** Checks type, size and row count before anything is parsed into shipments. */
export function readTable(name: string, size: number, text: string): ReadResult {
  if (!/\.csv$/i.test(name)) return { ok: false, message: "This file was not read. Choose a .csv file. Excel files can be saved as CSV first." };
  if (size > MAX_BYTES) return { ok: false, message: "This file was not read. It is larger than 15 MB." };
  const t = parseCsv(text.replace(/^\ufeff/, ""));
  if (t.length < 2) return { ok: false, message: "No rows found. Check the file has a header row and at least one data row." };
  if (t.length - 1 > MAX_ROWS) return { ok: false, message: `This file has more than ${MAX_ROWS.toLocaleString("en")} rows. Split it and upload the parts one at a time.` };
  return { ok: true, table: { hdr: t[0]!.map((h) => h.trim()), data: t.slice(1) } };
}

export type ColumnMap = Record<Field, number>;
export function autoMap(hdr: string[]): ColumnMap {
  const H = hdr.map(headerKey);
  const m = {} as ColumnMap;
  (Object.keys(ALIASES) as Field[]).forEach((k) => {
    m[k] = H.findIndex((h) => (ALIASES[k] as readonly string[]).includes(h));
  });
  return m;
}
export const matched = (m: ColumnMap) => FIELDS.filter(([k]) => m[k] > -1).length;
/** The file does not look like ours: no Customer column, or fewer than two columns recognised. */
export function mismatch(m: ColumnMap): boolean {
  return m.cust < 0 || matched(m) < 2;
}

export type Cls = "ok" | "warn" | "err" | "dup";
export interface ReviewItem {
  /** spreadsheet row number, counting the header as row 1 */
  n: number;
  row: ImportedRow;
  errors: string[];
  warnings: string[];
  dup: boolean;
  cls: Cls;
}
export interface Review {
  items: ReviewItem[];
  counts: Record<Cls, number>;
}

export function review(table: Table, map: ColumnMap, existing: Shipment[], today: string): Review {
  const seen = new Set<string>();
  existing.forEach((r) => {
    seen.add(r.ref);
    seen.add(`${r.cust}|${r.cargo}|${r.eta}`);
  });
  const counts: Record<Cls, number> = { ok: 0, warn: 0, err: 0, dup: 0 };
  let gen = 0;
  const items = table.data.map((c, i): ReviewItem => {
    const v = (k: Field) => (map[k] > -1 ? (c[map[k]] ?? "").trim() : "");
    const errors: string[] = [];
    const warnings: string[] = [];
    const cust = v("cust");
    if (!cust) errors.push("Customer is missing");
    const ty = v("type");
    if (!/exp|imp/i.test(ty)) warnings.push("Type unclear");
    const port = normPort(v("port"));
    if (!port) warnings.push("Unknown port");
    let eta = parseDate(v("eta"));
    if (eta && !eta.startsWith("20")) eta = null;
    if (!eta) warnings.push(v("eta") ? "Invalid date" : "No date");
    const hs = v("hs").replace(/\D/g, "");
    if (!hs) warnings.push("Missing HS code");
    const cargo = v("cargo") || "General cargo";
    const ref = v("ref") || `NEW-${existing.length + 3000 + ++gen}`;
    const k2 = `${cust || "—"}|${cargo}|${eta}`;
    const dup = seen.has(ref) || seen.has(k2);
    if (!dup) {
      seen.add(ref);
      seen.add(k2);
    }
    const cls: Cls = errors.length ? "err" : dup ? "dup" : warnings.length ? "warn" : "ok";
    counts[cls]++;
    void today;
    return {
      n: i + 2, errors, warnings, dup, cls,
      row: {
        ref, cust: cust || "—", cargo, hs, flags: warnings.slice(),
        type: /exp/i.test(ty) ? "Export" : "Import",
        origin: v("origin"), dest: v("dest"),
        port: port ?? (v("port") || "—"), region: port ? PORTS[port] ?? null : null,
        truckType: normTruck(v("truck")), eta, status: normStatus(v("status")),
      },
    };
  });
  return { items, counts };
}

export interface PickOptions {
  skipDups: boolean;
  includeWarn: boolean;
}
/** Errors are never imported. Duplicates and warnings follow the two switches. */
export function pick(items: ReviewItem[], o: PickOptions): ReviewItem[] {
  return items.filter((x) => x.cls !== "err" && !(x.dup && o.skipDups) && !(x.warnings.length && !x.dup && !o.includeWarn) );
}

/** Builds the shipments to save. A reference that is already taken gets "-2" added. */
export function toShipments(items: ReviewItem[], existing: Shipment[], nowIso: string): Shipment[] {
  const taken = new Set(existing.map((r) => r.ref));
  return items.map((x) => {
    let ref = x.row.ref;
    while (taken.has(ref)) ref += "-2";
    taken.add(ref);
    return makeShipmentFromImport({ ...x.row, ref }, nowIso);
  });
}

/* ---------- export ---------- */
/** Stops a spreadsheet from running a cell that starts with = + - or @ as a formula. */
export const safeCell = (c: unknown): unknown => (typeof c === "string" && /^[=+\-@\t\r]/.test(c) ? `'${c}` : c);

export function toCsv(rows: unknown[][]): string {
  return (
    "\ufeff" +
    rows
      .map((r) =>
        r
          .map((c) => {
            const s = String(c ?? "");
            return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
          })
          .join(","),
      )
      .join("\r\n")
  );
}

export const EXPORT_HEAD = ["Shipment ID", "Customer", "Type", "Origin", "Destination", "Port", "Region", "Goods", "HS code", "Vehicle type", "ETA", "Status", "Delay (days)", "Flags"];
export function shipmentRows(list: Shipment[]): unknown[][] {
  return [
    EXPORT_HEAD,
    ...list.map((r) =>
      [r.ref, r.cust, r.type, r.origin, r.dest, r.port, r.region ?? "", r.cargo, r.hs || "", r.truckType || "", r.eta ?? "", r.status, r.delay || 0, (r.flags ?? []).join("; ")].map(safeCell),
    ),
  ];
}

const countBy = (rows: Shipment[], k: "status" | "region"): unknown[][] => {
  const m = new Map<string, number>();
  rows.forEach((r) => m.set(String(r[k] ?? "—") || "—", (m.get(String(r[k] ?? "—") || "—") ?? 0) + 1));
  return [...m.entries()];
};
export function summaryRows(rows: Shipment[], today: string): unknown[][] {
  const done = rows.filter((r) => r.status === "Delivered");
  const ontime = done.length ? Math.round((done.filter((r) => !(r.delay > 0)).length / done.length) * 100) : 0;
  return [
    ["Metric", "Value"],
    ["Total shipments", rows.length],
    ["Imports", rows.filter((r) => r.type === "Import").length],
    ["Exports", rows.filter((r) => r.type === "Export").length],
    ["On-time delivery %", ontime],
    ["Generated", today],
    [""],
    ["Status", "Count"],
    ...countBy(rows, "status"),
    [""],
    ["Region", "Count"],
    ...countBy(rows, "region"),
  ];
}
