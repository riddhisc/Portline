import type { Shipment, ShipmentType, Status } from "./types";

export interface ImportedRow {
  ref: string;
  cust: string;
  cargo: string;
  hs: string;
  flags: string[];
  type: ShipmentType;
  origin: string;
  dest: string;
  port: string;
  region: string | null;
  truckType: string;
  eta: string | null;
  status: Status;
}

export function makeShipmentFromImport(r: ImportedRow, nowIso: string): Shipment {
  return {
    ...r,
    delay: 0,
    history: [{ t: nowIso, e: "Imported from file" }],
    notes: [],
    contact: "", email: "", phone: "", weight: "", pkgs: "",
    actual: "",
  };
}
