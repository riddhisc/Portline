import { describe, expect, it } from "vitest";
import { STAGES, activeJobs, demoMilestone, stageFor } from "./driver";
import { assignTruck, sampleTrucks, type OpState } from "./fleet";
import { seedShipments } from "./seed";

const NOW = "2026-12-22T10:00:00.000Z";
const fresh = (): OpState => ({ trucks: sampleTrucks(NOW), shipments: seedShipments("2026-12-22", NOW) });
const open = (s: OpState) => s.shipments.find((r) => r.status === "Ordered" && r.type === "Import")!;

describe("driver stages", () => {
  it("only uses milestone event names the API accepts from drivers", () => {
    const ok = ["truck.arrived_pickup", "pickup.completed", "truck.departed_pickup", "truck.in_transit", "truck.arrived_consignee", "delivery.completed"];
    STAGES.filter((s) => !s.opsOnly).forEach((s) => expect(ok).toContain(s.event));
    expect(stageFor("gate_in")!.opsOnly).toBe(true);
  });
  it("lists only jobs that are not delivered", () => {
    const s = fresh();
    expect(activeJobs(s.shipments).every((r) => r.status !== "Delivered")).toBe(true);
  });
});

describe("demoMilestone", () => {
  it("adds a history line without changing status for a non-status step", () => {
    const s = fresh();
    const o = open(s);
    const r = demoMilestone(s, o.ref, stageFor("arrived_pickup")!, "2026-12-22", NOW);
    expect(r.ok).toBe(true);
    const n = r.state.shipments.find((x) => x.ref === o.ref)!;
    expect(n.status).toBe(o.status);
    expect(n.history[0]!.e).toContain("Reached pickup");
    expect(s.shipments.find((x) => x.ref === o.ref)!.history.length).toBe(o.history.length); // input untouched
  });
  it("departing moves the job to In transit", () => {
    const s = fresh();
    const o = open(s);
    const r = demoMilestone(s, o.ref, stageFor("departed")!, "2026-12-22", NOW);
    expect(r.state.shipments.find((x) => x.ref === o.ref)!.status).toBe("In transit");
  });
  it("delivering closes the job and frees its truck", () => {
    let s = fresh();
    const o = open(s);
    const t = s.trucks.find((x) => x.status === "Available")!;
    const a = assignTruck(s, o.ref, t.id, true, "test override reason", NOW);
    if (a.ok) s = a.state;
    const r = demoMilestone(s, o.ref, stageFor("delivered")!, "2026-12-22", NOW);
    expect(r.ok).toBe(true);
    const n = r.state.shipments.find((x) => x.ref === o.ref)!;
    expect(n.status).toBe("Delivered");
    expect(n.actual).toBe("2026-12-22");
    if (a.ok) expect(r.state.trucks.find((x) => x.id === t.id)!.status).toBe("Available");
  });
  it("refuses a delivered or held job", () => {
    const s = fresh();
    const d = s.shipments.find((r) => r.status === "Delivered")!;
    expect(demoMilestone(s, d.ref, stageFor("departed")!, "2026-12-22", NOW).ok).toBe(false);
    const h = s.shipments.find((r) => r.status === "Held");
    if (h) expect(demoMilestone(s, h.ref, stageFor("departed")!, "2026-12-22", NOW).ok).toBe(false);
  });
});
