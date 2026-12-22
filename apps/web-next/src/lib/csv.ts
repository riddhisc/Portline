import { PORTS, iso } from "./domain";
import { makeShipmentFromImport } from "./importRow";
import type { Shipment, Status } from "./types";

/** Column-name aliases, matched after lower-casing and stripping punctuation. */
export const ALIASES = {
  ref: ["ref", "reference", "shipmentid", "shipment", "id", "orderno", "order"],
  cust: ["customer", "client", "consignee", "party"],
  type: ["type", "direction", "flow"],
  origin: ["origin", "from", "source"],
  dest: ["destination", "dest", "to"],
  port: ["port", "portofentry", "gateway"],
  cargo: ["cargo", "goods", "description", "item"],
  hs: ["hs", "hscode", "hsn", "hsncode"],
  truck: ["trucktype", "truck", "vehicle", "vehicletype"],
  eta: ["eta", "date", "deliverydate", "due", "duedate"],
  status: ["status", "state"],
} as const;
export type Field = keyof typeof ALIASES;

export const headerKey = (h: string) => String(h).toLowerCase().replace(/[^a-z0-9]/g, "");

/** Small RFC 4180 style parser: quoted fields, escaped quotes, CRLF or LF, blank lines skipped. */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let f = "";
  let quoted = false;
  const end = () => {
    row.push(f);
    f = "";
    if (row.some((x) => x.trim())) rows.push(row);
    row = [];
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i]!;
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          f += '"';
          i++;
        } else quoted = false;
      } else f += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") {
      row.push(f);
      f = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      end();
    } else f += c;
  }
  end();
  return rows;
}

function fm(y: number, m: number, d: number): string | null {
  return m < 1 || m > 12 || d < 1 || d > 31 ? null : `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}
/** Accepts 2026-12-05, 05/12/2026, 5-12-26 (day first) and "5 Dec 2026". Returns null when unreadable. */
export function parseDate(raw: string): string | null {
  const v = (raw || "").trim();
  if (!v) return null;
  let m = v.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
  if (m) return fm(+m[1]!, +m[2]!, +m[3]!);
  m = v.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})$/);
  if (m) {
    let y = +m[3]!;
    if (y < 100) y += 2000;
    return fm(y, +m[2]!, +m[1]!);
  }
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? null : iso(d);
}
export function normPort(raw: string): string | null {
  const v = (raw || "").toLowerCase();
  if (/jnpt|nhava|jawahar/.test(v)) return "JNPT";
  if (/mundra/.test(v)) return "Mundra";
  if (/chennai|madras/.test(v)) return "Chennai";
  if (/kolkata|calcutta|haldia/.test(v)) return "Kolkata";
  if (/delhi|icd|tughlak/.test(v)) return "Delhi ICD";
  return null;
}
export function normTruck(raw: string): string {
  const v = (raw || "").toLowerCase();
  if (/reef|cold|refrig/.test(v)) return "Refrigerated";
  if (/tank/.test(v)) return "Tanker";
  if (/flat/.test(v)) return "Flatbed";
  if (/box/.test(v)) return "Box truck";
  if (/van/.test(v)) return "Van";
  return "Container truck";
}
export function normStatus(raw: string): Status {
  const v = (raw || "").toLowerCase();
  if (/out for|last mile/.test(v)) return "Out for Delivery";
  if (/deliver/.test(v)) return "Delivered";
  if (/document/.test(v)) return "Documentation";
  if (/hold/.test(v)) return "Held";
  if (/custom|clear/.test(v)) return "Customs";
  if (/transit|road|ship|dispatch/.test(v)) return "In transit";
  return "Ordered";
}

export interface ImportReport {
  error?: "empty" | "header";
  headers?: string[];
  read: number;
  added: number;
  duplicates: number;
  tidied: number;
  review: number;
  empty: number;
  lines: string[];
}

export interface ImportOutcome {
  report: ImportReport;
  added: Shipment[];
}

/** Turns CSV text into new shipments. Existing shipments are never changed; duplicates are skipped. */
export function importCsv(text: string, existing: Shipment[], today: string, nowIso: string): ImportOutcome {
  const blank: ImportReport = { read: 0, added: 0, duplicates: 0, tidied: 0, review: 0, empty: 0, lines: [] };
  const T = parseCsv(text);
  if (T.length < 2) return { report: { ...blank, error: "empty" }, added: [] };
  const H = T[0]!.map(headerKey);
  const col = {} as Record<Field, number>;
  (Object.keys(ALIASES) as Field[]).forEach((k) => {
    col[k] = H.findIndex((h) => (ALIASES[k] as readonly string[]).includes(h));
  });
  const hit = (Object.keys(col) as Field[]).filter((k) => col[k] > -1).length;
  if (hit < 2 || (col.ref < 0 && col.cust < 0)) {
    return {
      report: { ...blank, error: "header", headers: T[0]!.map((x) => String(x).trim()).filter(Boolean).slice(0, 12) },
      added: [],
    };
  }
  const R: ImportReport = { ...blank, read: T.length - 1, lines: [] };
  const seen = new Set<string>();
  existing.forEach((r) => {
    seen.add(r.ref);
    seen.add(`${r.cust}|${r.cargo}|${r.eta}`);
  });
  const out: Shipment[] = [];
  T.slice(1).forEach((c, i) => {
    const v = (k: Field) => (col[k] > -1 ? (c[col[k]] ?? "").trim() : "");
    if (!v("ref") && !v("cust") && !v("cargo") && !v("port") && !v("eta")) {
      R.empty++;
      R.lines.push(`Row ${i + 2}: no shipment ID, customer, goods, port or date, skipped`);
      return;
    }
    const flags: string[] = [];
    const ty = v("type");
    const type = /exp/i.test(ty) ? "Export" : /imp/i.test(ty) ? "Import" : null;
    if (!type) flags.push("Type unclear");
    const port = normPort(v("port"));
    if (port) {
      if (port !== v("port")) R.tidied++;
    } else flags.push("Unknown port");
    const eta = parseDate(v("eta"));
    if (eta) {
      if (eta !== v("eta")) R.tidied++;
    } else flags.push(v("eta") ? "Invalid date" : "No date");
    const hs = v("hs").replace(/\D/g, "");
    if (!hs) flags.push("Missing HS code");
    let ref = v("ref");
    let n = 3000 + existing.length + out.length;
    if (!ref) {
      while (seen.has(`NEW-${n}`)) n++;
      ref = `NEW-${n}`;
    }
    const cust = v("cust") || "Unknown customer";
    const cargo = v("cargo") || "General cargo";
    const k2 = `${cust}|${cargo}|${eta}`;
    if (seen.has(ref) || seen.has(k2)) {
      R.duplicates++;
      R.lines.push(
        `Row ${i + 2}: ${seen.has(ref) ? `shipment ${ref} already exists` : "same customer, goods and date as an existing shipment"}, skipped`,
      );
      return;
    }
    seen.add(ref);
    seen.add(k2);
    if (flags.length) {
      R.review++;
      R.lines.push(`Row ${i + 2} (${ref}): ${flags.join(", ")}`);
    }
    out.push(
      makeShipmentFromImport(
        {
          ref, cust, cargo, hs, flags,
          type: type ?? "Import",
          origin: v("origin"),
          dest: v("dest"),
          port: port ?? (v("port") || "—"),
          region: port ? PORTS[port] ?? null : null,
          truckType: normTruck(v("truck")),
          eta,
          status: normStatus(v("status")),
        },
        nowIso,
      ),
    );
  });
  R.added = out.length;
  return { report: R, added: out };
}

export const MESSY_SAMPLE = [
  "Shipment ID,Customer,Direction,Origin,Destination,Port,Goods,HS Code,Vehicle,Delivery Date,Status",
  "IMP-1003,Vega Auto Parts,import,Hamburg,Mumbai,JNPT,Brake assemblies,870830,box,28/11/2026,in transit",
  "IMP-5001,Rao Electronics,Import,Shenzhen,Mumbai,Nhava Sheva,LED panels,853950,container,02/12/2026,ordered",
  "IMP-5002,Rao Electronics,IMPORT,Shenzhen,Mumbai,nhava sheva,LED panels,,container,32/13/2026,ordered",
  "EXP-5003,Sundar Tea Co,export,Kolkata,London,Haldia,Black tea,090240,reefer,5 Dec 2026,customs",
  "EXP-5004,Sundar Tea Co,Export,Kolkata,London,Calcutta,Black tea,090240,Container,2026-12-05,Customs",
  "IMP-5005,Patel Agro,Import,Santos,Mundra,Mundra Port,Soy meal,,tanker,03-12-2026,held",
  "EXP-5006,Lotus Handicrafts,export,Jaipur,Paris,Dry Port X,Wood carvings,442090,box truck,,ordered",
  "IMP-5007,Fresh Basket,Import,Auckland,Chennai,Madras,Kiwi fruit,081050,cold,01/12/2026,delivered",
  "EXP-5008,Orion Steel,Export,Pune,Doha,JNPT,Steel pipes,730630,flatbed,29-11-2026,in transit",
].join("\n");

export const TEMPLATE_CSV =
  "Shipment ID,Customer,Direction,Origin,Destination,Port,Goods,HS Code,Vehicle,Delivery Date,Status\n" +
  "IMP-9001,Example Customer,Import,Shanghai,Mumbai,JNPT,Cotton fabric,520811,Container truck,2026-12-31,Ordered\n";
