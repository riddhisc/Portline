import { z } from "zod";
import { STATUSES, type Shipment } from "./types";
import { seedShipments } from "./seed";
import { PORTS, addDays, todayISO } from "./domain";

export const KEY = "pl-ship";
export const BACKUP_KEY = "pl-ship-backup";

/** Checks each stored record. Fields the old app adds (truck links, notes) pass through untouched. */
export const RowSchema = z.looseObject({
  ref: z.string().min(1),
  cust: z.string().default(""),
  type: z.enum(["Import", "Export"]).default("Import"),
  origin: z.string().default(""),
  dest: z.string().default(""),
  port: z.string().default(""),
  region: z.string().nullish(),
  cargo: z.string().default(""),
  hs: z.string().default(""),
  truckType: z.string().default("Container truck"),
  eta: z.string().nullable().default(null),
  status: z.enum(STATUSES).default("Ordered"),
  delay: z.number().default(0),
  flags: z.array(z.string()).default([]),
  history: z.array(z.object({ t: z.string(), e: z.string() })).default([]),
  notes: z.array(z.unknown()).default([]),
  contact: z.string().default(""),
  email: z.string().default(""),
  phone: z.string().default(""),
  weight: z.union([z.string(), z.number()]).default(""),
  pkgs: z.union([z.string(), z.number()]).default(""),
  actual: z.string().default(""),
});

export interface LoadResult {
  rows: Shipment[];
  skipped: number;
}

/** Validates a list of shipment records from any source and fills defaults. Bad records are counted, not shown. */
export function normalizeShipments(raw: unknown[]): LoadResult {
  const rows: Shipment[] = [];
  let skipped = 0;
  for (const item of raw) {
    const r = RowSchema.safeParse(item);
    if (!r.success) {
      skipped++;
      continue;
    }
    const o = r.data as unknown as Shipment;
    if (!o.region && PORTS[o.port]) o.region = PORTS[o.port];
    if (!o.history.length) o.history = [{ t: new Date().toISOString(), e: "Record created" }];
    if (!o.actual && o.status === "Delivered" && o.eta) o.actual = addDays(o.eta, o.delay);
    rows.push(o);
  }
  return { rows, skipped };
}

export function parseStored(json: string): LoadResult {
  const raw: unknown = JSON.parse(json);
  return Array.isArray(raw) ? normalizeShipments(raw) : { rows: [], skipped: 0 };
}

export function loadShipments(): LoadResult {
  try {
    const s = localStorage.getItem(KEY);
    if (s) return parseStored(s);
  } catch {
    /* storage blocked or the JSON is damaged: fall through to the sample data */
  }
  return { rows: seedShipments(todayISO()), skipped: 0 };
}

export function saveShipments(rows: Shipment[]): boolean {
  try {
    localStorage.setItem(KEY, JSON.stringify(rows));
    return true;
  } catch {
    return false;
  }
}

export function backupShipments(rows: Shipment[]): void {
  try {
    localStorage.setItem(BACKUP_KEY, JSON.stringify(rows));
  } catch {
    /* a missing backup only disables Undo */
  }
}
export function loadBackup(): Shipment[] | null {
  try {
    const b = localStorage.getItem(BACKUP_KEY);
    return b ? parseStored(b).rows : null;
  } catch {
    return null;
  }
}
