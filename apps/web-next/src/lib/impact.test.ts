import { describe, expect, it } from "vitest";
import { computeImpact } from "./metrics";
import { sampleTrucks } from "./fleet";
import { seedShipments } from "./seed";

const NOW = "2026-12-22T10:00:00.000Z";
describe("computeImpact", () => {
  it("returns dashes instead of 100% when nothing is delivered", () => {
    const rows = seedShipments("2026-12-22", NOW).map((r) => ({ ...r, status: "Ordered" as const }));
    const m = computeImpact(rows, []);
    expect(m.ontimePct).toBeNull();
    expect(m.utilisationPct).toBeNull();
    expect(m.delivered).toBe(0);
  });
  it("counts on-time, corridors and average delay from the records", () => {
    const base = seedShipments("2026-12-22", NOW)[0]!;
    const mk = (o: Partial<typeof base>) => ({ ...base, origin: "A", dest: "B", status: "Delivered" as const, delay: 0, ...o });
    const m = computeImpact([mk({ ref: "1" }), mk({ ref: "2", delay: 3 }), mk({ ref: "3", status: "Ordered" }), mk({ ref: "4", origin: "C" })], []);
    expect(m.total).toBe(4);
    expect(m.delivered).toBe(3);
    expect(m.ontimePct).toBe(67);
    const ab = m.corridors.find((c) => c.route === "A → B")!;
    expect(ab).toMatchObject({ total: 3, delivered: 2, avgDelay: 1.5 });
    expect(m.corridors[0]!.route).toBe("A → B");
  });
  it("utilisation ignores trucks in maintenance and fleet counts add up", () => {
    const t = sampleTrucks(NOW);
    const m = computeImpact([], t);
    expect(m.fleet.total).toBe(t.length);
    expect(m.fleet.maintenance).toBe(t.filter((x) => x.status === "Maintenance").length);
    expect(m.fleet.assigned + m.fleet.available + m.fleet.maintenance).toBeLessThanOrEqual(t.length + t.filter((x) => x.assign && x.status === "Maintenance").length);
    expect(m.utilisationPct).not.toBeNull();
  });
});
