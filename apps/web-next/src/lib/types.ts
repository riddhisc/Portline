export const STATUSES = [
  "Ordered",
  "Documentation",
  "Customs",
  "In transit",
  "Out for Delivery",
  "Delivered",
  "Held",
] as const;
export type Status = (typeof STATUSES)[number];
export type ShipmentType = "Import" | "Export";

export interface HistoryEntry {
  t: string;
  e: string;
}

/** Same shape as the current Portline app stores in localStorage ("pl-ship"), so both apps read the same data. */
export interface Shipment {
  ref: string;
  cust: string;
  type: ShipmentType;
  origin: string;
  dest: string;
  port: string;
  region?: string | null;
  cargo: string;
  hs: string;
  truckType: string;
  eta: string | null;
  status: Status;
  delay: number;
  flags: string[];
  history: HistoryEntry[];
  notes: unknown[];
  contact: string;
  email: string;
  phone: string;
  weight: string | number;
  pkgs: string | number;
  actual: string;
  truckId?: string;
  truckName?: string;
  heldFrom?: string | null;
  [extra: string]: unknown;
}
