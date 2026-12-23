/** Field Guide content. Plain data so it can be tested and edited without touching the page. */
export interface Card { title: string; text: string; tag?: string }
export interface Term { short: string; long: string; text: string }
export interface Corridor { name: string; km: number; time: string }
export interface Step { title: string; text: string; href: string; go: string }
export type Block =
  | { kind: "flow"; labels: string[]; gapAfter?: number }
  | { kind: "cards"; cards: Card[] }
  | { kind: "timeline"; items: Array<{ time: string; title: string; text: string }> }
  | { kind: "note"; text: string }
  | { kind: "two"; left: { title: string; items: string[]; tone: "real" | "sim" }; right: { title: string; items: string[]; tone: "real" | "sim"; ordered?: boolean } }
  | { kind: "glossary"; terms: Term[] }
  | { kind: "corridors"; rows: Corridor[] }
  | { kind: "steps"; steps: Step[] };
export interface Chapter { key: string; title: string; lead: string; blocks: Block[] }

export const CHAPTERS: Chapter[] = [
  {
    key: "the-problem", title: "The problem", lead: "Moving a container the last stretch from port to warehouse is where visibility is usually lost.",
    blocks: [
      { kind: "flow", labels: ["Ship", "Port", "Truck", "Warehouse"], gapAfter: 1 },
      { kind: "cards", cards: [
        { title: "Systems do not talk", text: "Ocean paperwork sits in one system, trucks are arranged over WhatsApp and phone calls. Nobody sees the whole journey." },
        { title: "The last stretch is a blind spot", text: "Once a container is released, trucks often hear late, and port storage fees (demurrage) keep adding up each day it waits." },
        { title: "Phones are not perfect", text: "GPS can drop and batteries die. Portline never invents a location. It shows that location is off and keeps the real step." },
        { title: "Paperwork stops trucks", text: "Lorry receipts, e-way bills and container numbers must be right, or a truck can be held at a border or port gate." },
      ] },
      { kind: "note", text: "Portline runs the road leg. Maritera is the companion system for the ocean and customs leg." },
    ],
  },
  {
    key: "a-day-in-the-deployment", title: "An example day", lead: "One illustrative working day, from the morning fleet check to proof of delivery.",
    blocks: [
      { kind: "timeline", items: [
        { time: "06:00", title: "Check the fleet", text: "Dispatch opens Fleet and confirms which trucks and drivers are ready." },
        { time: "09:30", title: "Container released", text: "The ocean side tells Portline a container can be collected. Dispatch assigns a truck that fits the vehicle type, load and region." },
        { time: "11:15", title: "Driver sets off", text: "The driver opens Driver mode on a phone and taps Departed pickup. If location is off, the step is still saved." },
        { time: "14:45", title: "State border check", text: "The e-way bill and lorry receipt are checked against the load." },
        { time: "17:30", title: "Delivered", text: "The driver taps Delivered and uploads the signed proof of delivery." },
      ] },
      { kind: "note", text: "This is an example of the intended flow, not a record of real shipments." },
    ],
  },
  {
    key: "architecture", title: "Architecture and outbox", lead: "How a tap in the browser becomes a safe, signed message to Maritera.",
    blocks: [
      { kind: "flow", labels: ["Browser", "Portline API", "Database", "Outbox sender", "Maritera"] },
      { kind: "cards", cards: [
        { title: "Outbox", text: "Every change and the message about it are saved together. A background sender delivers the message, retries if Maritera is down, and keeps failures for review.", tag: "Reliable" },
        { title: "Signed messages", text: "Each message carries a signature made with a shared secret and a timestamp. Anything forged or replayed is rejected.", tag: "Secure" },
        { title: "Audit trail", text: "Every change records who did it, when, and what changed. Nothing is silently overwritten.", tag: "Traceable" },
      ] },
      { kind: "note", text: "Admins can see queued, sent and failed messages on the Outbox page." },
    ],
  },
  {
    key: "real-vs-simulated", title: "Real and simulated", lead: "What is genuinely working, and what is simulated or not yet proven.",
    blocks: [
      { kind: "two",
        left: { title: "Real", tone: "real", items: ["Portline API and database", "Driver mode steps and proof-of-delivery upload", "Transactional outbox with replay", "Browser location, or location off if declined", "Signed messages and retries, built and tested here"] },
        right: { title: "Simulated or not proven", tone: "sim", items: ["Customs systems (ICEGATE, port systems)", "FASTag toll data", "Ship positions at sea", "Demo shipments and customers", "A live connection to a hosted Maritera has not been verified end to end"] } },
      { kind: "note", text: "Built, not switched on yet: checks for container numbers, GSTIN, vehicle registration and e-way bill validity exist but are not yet applied to incoming data." },
    ],
  },
  {
    key: "glossary-india-trucking", title: "Glossary", lead: "Plain meanings for the terms you will see in Portline.",
    blocks: [{ kind: "glossary", terms: [
      { short: "LR", long: "Lorry Receipt", text: "The transporter's receipt for the cargo and the terms of carriage." },
      { short: "E-way bill", long: "Electronic way bill", text: "Required for moving goods worth over ₹50,000. Validity is counted in distance, about 200 km per day." },
      { short: "GSTIN", long: "GST number", text: "15-character tax ID with a check digit." },
      { short: "IEC", long: "Import Export Code", text: "10-digit business ID needed for customs." },
      { short: "HSN", long: "Harmonized System code", text: "6 to 8 digit code that says what the goods are." },
      { short: "CHA", long: "Customs House Agent", text: "Licensed agent who clears goods through customs." },
      { short: "CFS", long: "Container Freight Station", text: "Facility near a port where containers are unpacked and inspected." },
      { short: "ICD", long: "Inland Container Depot", text: "A dry port inland, with customs and rail links." },
      { short: "Shipping bill", long: "Export declaration", text: "Filed by the exporter before the container enters the port." },
      { short: "Bill of entry", long: "Import declaration", text: "Filed by the importer or agent to clear goods." },
      { short: "Demurrage", long: "Port storage fee", text: "Charged by the port when a container stays past its free days." },
      { short: "Detention", long: "Container holding fee", text: "Charged by the shipping line when a container is kept too long outside the port." },
      { short: "FASTag", long: "Electronic toll tag", text: "RFID tag used to pay tolls on national highways." },
      { short: "Free days", long: "Grace period", text: "A set number of days before port storage fees start. It varies by port and line." },
    ] }],
  },
  {
    key: "corridors", title: "Corridors", lead: "The main port and industrial routes Portline is built around.",
    blocks: [
      { kind: "corridors", rows: [
        { name: "Pune Chakan to JNPT", km: 140, time: "4 to 6 h" }, { name: "Nashik to JNPT", km: 185, time: "6 to 8 h" },
        { name: "Ahmedabad Sanand to Mundra", km: 350, time: "9 to 12 h" }, { name: "Delhi NCR to ICD Tughlakabad", km: 45, time: "2 to 3 h" },
        { name: "Delhi NCR to Mundra", km: 1100, time: "32 to 40 h" }, { name: "Sriperumbudur to Chennai Port", km: 65, time: "3 to 4 h" },
        { name: "Durgapur to Kolkata Port", km: 175, time: "5 to 7 h" },
      ] },
      { kind: "note", text: "Distances and times are approximate. Tolls, monsoon and port gate queues change them. Bar length uses a square-root scale so short routes stay visible." },
    ],
  },
  {
    key: "how-to-use", title: "How to use", lead: "Six places to start.",
    blocks: [
      { kind: "steps", steps: [
        { title: "Plan and dispatch", text: "See every job, its vehicle type and ETA.", href: "/shipments/", go: "Open Shipments" },
        { title: "Manage the fleet", text: "Check which trucks are free, set drivers, log maintenance.", href: "/fleet/", go: "Open Fleet" },
        { title: "Drive a job", text: "The phone view for drivers: steps and proof of delivery.", href: "/driver/", go: "Open Driver mode" },
        { title: "Watch the numbers", text: "On-time rate, fleet use and corridor times from your records.", href: "/impact/", go: "Open Impact" },
        { title: "Bring data in or out", text: "Import shipments from a CSV with a review step, or export them.", href: "/data/", go: "Open Data centre" },
        { title: "Check the integration", text: "See messages to Maritera and send failed ones again. Admin only.", href: "/outbox/", go: "Open Outbox" },
      ] },
      { kind: "note", text: "Other systems connect with an API key and a signature on every request. Ready-made Postman and Bruno collections are in the project under docs/api-collection." },
    ],
  },
  {
    key: "limitations-and-roadmap", title: "Limits and roadmap", lead: "What Portline does not do yet, and what is planned.",
    blocks: [{ kind: "two",
      left: { title: "Today", tone: "sim", items: ["Customs data arrives through Maritera, not directly from the government system.", "Money is in Indian rupees only.", "One operator per deployment.", "Container, GSTIN and vehicle checks are built but not yet enforced.", "The message sender runs inside the API. One server copy is recommended."] },
      right: { title: "Next", tone: "real", ordered: true, items: ["Direct customs filing (ICEGATE)", "FASTag toll data for better arrival times", "Deliveries with several stops", "Offline driver app for areas with no signal"] } }],
  },
];

export const chapterByKey = (k: string) => CHAPTERS.find((c) => c.key === k);
/** Bar width in percent. Square-root scale so short routes stay visible. */
export const barWidth = (km: number, max: number) => Math.round(8 + Math.sqrt(km / max) * 92);
export const matchTerm = (t: Term, q: string) => !q.trim() || `${t.short} ${t.long} ${t.text}`.toLowerCase().includes(q.trim().toLowerCase());
