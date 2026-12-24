/*
 * Fields Maritera requires per event type. This mirrors the Portline API (REQUIRED_DATA_FIELDS in
 * apps/api/app/services/outbox.py) so the Outbox page can ask for the missing values. The API still checks every
 * value itself and refuses anything that is not a missing field, so a stale copy here can never send bad data.
 */
export const REQUIRED_DATA_FIELDS: Record<string, readonly string[]> = {
  "job.created": ["job_ref", "customer_name", "type", "origin", "destination", "port"],
  "truck.assigned": ["job_ref", "truck_id", "truck_name", "truck_class"],
  "truck.departed_pickup": ["container_no", "location"],
  "container.gated_in_port": ["container_no", "port_node"],
  "road_leg.delayed": ["reason"],
  "truck.arrived_consignee": ["consignee_address"],
  "delivery.completed": ["delivered_at", "received_by"],
  "pod.uploaded": ["document_id", "filename"],
  "truck.compliance_issue": ["issue_type", "severity", "description"],
};

/** Required values that are empty in a held ("not sent") event, in the API's order. */
export function missingFields(eventType: string, payload: Record<string, unknown>): string[] {
  const data = (payload.data && typeof payload.data === "object" ? payload.data : {}) as Record<string, unknown>;
  return (REQUIRED_DATA_FIELDS[eventType] ?? []).filter((f) => data[f] === null || data[f] === undefined || data[f] === "");
}

export const fieldLabel = (f: string) => f.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

/** Trims the typed values. Returns an error when any is blank, too long or multi-line (the API enforces the same). */
export function cleanSupply(fields: string[], typed: Record<string, string>): { ok: true; supply: Record<string, string> } | { ok: false; error: string } {
  const supply: Record<string, string> = {};
  for (const f of fields) {
    const v = (typed[f] ?? "").trim();
    if (!v) return { ok: false, error: `${fieldLabel(f)} is blank. Enter the real value, or leave this event as it is.` };
    if (v.length > 255 || /[\x00-\x1f]/.test(v)) return { ok: false, error: `${fieldLabel(f)} must be one line of at most 255 characters.` };
    supply[f] = v;
  }
  return { ok: true, supply };
}
