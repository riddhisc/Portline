import { STATUSES, type Shipment, type Status } from "./types";

export const PORTS: Record<string, string> = {
  JNPT: "Mumbai / JNPT",
  Mundra: "Gujarat / Mundra",
  "Delhi ICD": "Delhi NCR",
  Chennai: "Chennai",
  Kolkata: "Kolkata",
};
export const REGIONS = [...Object.values(PORTS), "Unassigned"];

export const STATUS_COLOR: Record<Status, string> = {
  Ordered: "#8a9d9b",
  Customs: "#f2b61b",
  "In transit": "#3d9ad1",
  Delivered: "#2fbf6a",
  Held: "#e0600f",
  Documentation: "#9b8cff",
  "Out for Delivery": "#18c3c3",
};

const p2 = (n: number) => String(n).padStart(2, "0");
export function iso(d: Date): string {
  return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
}
export function addDays(dateIso: string, n: number): string {
  const d = new Date(`${dateIso}T00:00:00`);
  d.setDate(d.getDate() + n);
  return iso(d);
}
export function todayISO(): string {
  return iso(new Date());
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function fmtDate(d: string | null | undefined): string {
  if (!d) return "—";
  const [, m, day] = d.split("-");
  return `${Number(day)} ${MONTHS[Number(m) - 1] ?? ""}`;
}

/** Whole days past ETA for an open shipment, else 0. */
export function lateDays(o: Shipment, today: string): number {
  if (o.status === "Delivered" || !o.eta || o.eta >= today) return 0;
  return Math.round((new Date(`${today}T00:00:00`).getTime() - new Date(`${o.eta}T00:00:00`).getTime()) / 864e5);
}

/** Which documents a shipment needs, by direction and stage. */
export function requiredDocs(o: Pick<Shipment, "type" | "status">): string[] {
  const base =
    o.type === "Import"
      ? ["Commercial invoice", "Packing list", "Bill of lading"]
      : ["Commercial invoice", "Packing list", "Certificate of origin"];
  return ["Customs", "In transit", "Out for Delivery", "Delivered", "Held"].includes(o.status)
    ? [...base, "Customs document"]
    : base;
}
const DOCS_DUE: Status[] = ["Documentation", "Customs", "In transit", "Out for Delivery", "Held"];

/** `have` maps a shipment ref to the document kinds uploaded for it. */
export function missingDocs(o: Shipment, have: Record<string, string[]>): string[] {
  if (!DOCS_DUE.includes(o.status)) return [];
  const got = new Set(have[o.ref] ?? []);
  return requiredDocs(o).filter((k) => !got.has(k));
}

export function needsAttention(o: Shipment, today: string, have: Record<string, string[]>): boolean {
  return o.status === "Held" || lateDays(o, today) > 0 || o.flags.length > 0 || missingDocs(o, have).length > 0;
}

export type TagTone = "bad" | "warn";
export interface Tag {
  label: string;
  tone: TagTone;
}
export function attentionTags(o: Shipment, today: string, have: Record<string, string[]>): Tag[] {
  const tags: Tag[] = [];
  const d = lateDays(o, today);
  const m = missingDocs(o, have).length;
  if (o.status === "Held") tags.push({ label: "Held", tone: "bad" });
  if (d) tags.push({ label: `Late ${d} ${d > 1 ? "days" : "day"}`, tone: "bad" });
  if (o.flags.length) tags.push({ label: "Needs review", tone: "warn" });
  if (m) tags.push({ label: `${m} ${m > 1 ? "documents" : "document"} missing`, tone: "warn" });
  return tags;
}

/** One plain sentence on what to do next. Missing documents are shown as a tag, so the sentence leaves them out. */
export function nextStep(o: Shipment, today: string, have: Record<string, string[]>): string {
  const parts: string[] = [];
  if (o.status === "Held") parts.push("Customs hold. Ask the broker for the missing documents.");
  const d = lateDays(o, today);
  if (d) parts.push(`Late by ${d} day${d > 1 ? "s" : ""}. Tell the customer and check the truck.`);
  if (o.flags.length) parts.push(`Needs review: ${o.flags.join(", ")}.`);
  if (!parts.length) {
    const m = missingDocs(o, have);
    if (m.length) return `Needs ${m.join(", ")}.`;
    if (!o.truckId && (o.status === "Ordered" || o.status === "Customs")) return "No truck assigned yet.";
    if (o.truckId && o.status !== "Delivered") return `Vehicle: ${o.truckName ?? o.truckId}.`;
    return "On track.";
  }
  return parts.join(" ");
}

export const isStatus = (s: string): s is Status => (STATUSES as readonly string[]).includes(s);
