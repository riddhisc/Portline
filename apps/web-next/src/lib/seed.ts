import { PORTS, addDays } from "./domain";
import type { Shipment, Status } from "./types";

type Row = [string, string, "Import" | "Export", string, string, string, string, string, string, number, Status, number?];

const ROWS: Row[] = [
  ["IMP-1001", "Asha Textiles", "Import", "Shanghai", "Mumbai", "JNPT", "Cotton fabric", "520811", "Container truck", -6, "Delivered", 0],
  ["IMP-1002", "Kumar Pharma", "Import", "Rotterdam", "Chennai", "Chennai", "Vaccines", "300220", "Refrigerated", -3, "Delivered", 2],
  ["EXP-2001", "Meera Exports", "Export", "Ahmedabad", "Rotterdam", "Mundra", "Granite slabs", "680221", "Flatbed", -2, "Delivered", 0],
  ["IMP-1003", "Vega Auto Parts", "Import", "Hamburg", "Mumbai", "JNPT", "Brake assemblies", "870830", "Box truck", 2, "In transit"],
  ["EXP-2002", "Greenleaf Foods", "Export", "Kolkata", "Dubai", "Kolkata", "Frozen vegetables", "071080", "Refrigerated", 3, "Customs"],
  ["IMP-1004", "Orion Steel", "Import", "Busan", "Mundra", "Mundra", "Steel coils", "721070", "Flatbed", -2, "Held"],
  ["IMP-1005", "Bluewave Chemicals", "Import", "Antwerp", "Mumbai", "JNPT", "Solvents", "290511", "Tanker", 5, "Ordered"],
  ["EXP-2003", "Asha Textiles", "Export", "Surat", "Felixstowe", "JNPT", "Garments", "620342", "Container truck", 6, "Ordered"],
  ["IMP-1006", "Kumar Pharma", "Import", "Basel", "Delhi", "Delhi ICD", "Lab reagents", "382200", "Refrigerated", -1, "In transit"],
  ["EXP-2004", "Meera Exports", "Export", "Jaipur", "Singapore", "Mundra", "Marble tiles", "680291", "Container truck", 4, "In transit"],
  ["IMP-1007", "Vega Auto Parts", "Import", "Nagoya", "Chennai", "Chennai", "Engine parts", "840991", "Box truck", 1, "Customs"],
  ["EXP-2005", "Greenleaf Foods", "Export", "Nashik", "Rotterdam", "JNPT", "Grapes", "080610", "Refrigerated", 7, "Ordered"],
];

export function makeShipment(r: Row, today: string, nowIso: string): Shipment {
  const [ref, cust, type, origin, dest, port, cargo, hs, truckType, off, status, delay = 0] = r;
  const eta = addDays(today, off);
  return {
    ref, cust, type, origin, dest, port,
    region: PORTS[port],
    cargo, hs, truckType, eta, status, delay,
    flags: [],
    history: [{ t: nowIso, e: "Record created" }],
    notes: [],
    contact: "", email: "", phone: "", weight: "", pkgs: "",
    actual: status === "Delivered" ? addDays(eta, delay) : "",
  };
}

export function seedShipments(today: string, nowIso = new Date().toISOString()): Shipment[] {
  return ROWS.map((r) => makeShipment(r, today, nowIso));
}

/** 24 delivered shipments across the last six months, so the dashboard charts have something to show. */
export function demoShipments(today: string, nowIso = new Date().toISOString()): Shipment[] {
  const cs = ["Asha Textiles", "Kumar Pharma", "Vega Auto Parts", "Greenleaf Foods", "Orion Steel", "Meera Exports", "Bluewave Chemicals"];
  const po = ["JNPT", "Mundra", "Chennai", "Kolkata", "Delhi ICD"];
  const cg = ["Cotton fabric", "Vaccines", "Engine parts", "Frozen vegetables", "Steel coils", "Granite slabs", "Solvents"];
  const hs = ["520811", "300220", "840991", "071080", "721070", "680221", "290511"];
  const tt = ["Container truck", "Refrigerated", "Box truck", "Refrigerated", "Flatbed", "Flatbed", "Tanker"];
  const out: Shipment[] = [];
  for (let i = 0; i < 24; i++) {
    const im = i % 2 === 0;
    const k = i % 7;
    out.push(
      makeShipment(
        [`DEMO-${100 + i}`, cs[k]!, im ? "Import" : "Export", im ? "Overseas" : "India", im ? "India" : "Overseas", po[(i * 3) % 5]!, cg[k]!, hs[k]!, tt[k]!, -(14 + i * 7 + (i % 3) * 2), "Delivered", i % 5 === 0 ? 3 : i % 7 === 0 ? 1 : 0],
        today,
        nowIso,
      ),
    );
  }
  return out;
}
