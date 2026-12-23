import { addHistory, setShipmentStatus, type OpResult, type OpState } from "./fleet";
import type { Shipment, Status } from "./types";

export type StageId = "arrived_pickup" | "loaded" | "departed" | "arrived_consignee" | "gate_in" | "delivered";
export interface Stage {
  id: StageId;
  label: string;
  /** event type the Portline API records for this step */
  event: string;
  /** the status this step moves a shipment to, when it moves it */
  status?: Status;
  /** gate-in is an operations step; drivers cannot record it */
  opsOnly?: boolean;
}

/** Event names are the milestone types the API accepts from drivers (see MILESTONE_RANK in the API). */
export const STAGES: Stage[] = [
  { id: "arrived_pickup", label: "Reached pickup", event: "truck.arrived_pickup" },
  { id: "loaded", label: "Cargo loaded", event: "pickup.completed" },
  { id: "departed", label: "Departed pickup", event: "truck.departed_pickup", status: "In transit" },
  { id: "arrived_consignee", label: "Arrived at destination", event: "truck.arrived_consignee" },
  { id: "delivered", label: "Delivered", event: "delivery.completed", status: "Delivered" },
  { id: "gate_in", label: "Reached port gate", event: "container.gated_in_port", opsOnly: true },
];

export const stageFor = (id: string) => STAGES.find((s) => s.id === id);
export const activeJobs = (rows: Shipment[]) => rows.filter((r) => r.status !== "Delivered");

/** Demo mode: the step is written into this browser's shipment (history line, status, truck release on delivery). */
export function demoMilestone(s: OpState, ref: string, stage: Stage, today: string, now = new Date().toISOString()): OpResult {
  const o = s.shipments.find((r) => r.ref === ref);
  if (!o) return { ok: false, msg: "Shipment not found.", state: s, touched: [] };
  if (o.status === "Delivered") return { ok: false, msg: `${ref} is already delivered.`, state: s, touched: [] };
  if (o.status === "Held") return { ok: false, msg: `${ref} is on hold. Ask operations.`, state: s, touched: [] };
  let next = stage.status;
  if (stage.id === "gate_in") next = o.type === "Export" ? "Delivered" : "Customs";
  const h = addHistory(s, ref, `Driver milestone: ${stage.label}`, now);
  if (!next || next === o.status) return { ...h, msg: `Recorded "${stage.label}".` };
  const r = setShipmentStatus(h.state, ref, next, stage.label, today, now);
  return { ...r, msg: `Recorded "${stage.label}". Status is now ${next}.` };
}
