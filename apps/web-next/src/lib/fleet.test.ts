import { describe, expect, it } from "vitest";
import {
  addMaintenance, addNote, assignTruck, canonicalType, capacityTonnes, fits, releaseShipment, releaseTruck,
  sampleTrucks, saveDriver, setMaintenance, setShipmentStatus, suggestTruck, weightKg, type OpState,
} from "./fleet";
import { seedShipments } from "./seed";

const TODAY = "2026-12-22";
const NOW = "2026-12-22T10:00:00.000Z";
const fresh = (): OpState => ({ trucks: sampleTrucks(NOW), shipments: seedShipments(TODAY, NOW) });
const ship = (s: OpState, ref: string) => s.shipments.find((r) => r.ref === ref)!;
const truck = (s: OpState, name: string) => s.trucks.find((t) => t.name === name)!;

describe("parsers", () => {
  it("reads capacity and weight units", () => {
    expect(capacityTonnes("28 t")).toBe(28);
    expect(capacityTonnes("1500 kg")).toBe(1.5);
    expect(capacityTonnes("big")).toBeNull();
    expect(weightKg("2,500")).toBe(2500);
    expect(weightKg("2 t")).toBe(2000);
    expect(weightKg("heavy")).toBeNull();
    expect(canonicalType("reefer")).toBe("Refrigerated");
  });
});

describe("fits", () => {
  const s = fresh();
  it("rejects the wrong vehicle type", () => {
    expect(fits(ship(s, "IMP-1005"), truck(s, "CityBox 12"))?.code).toBe("type"); // tanker needed
  });
  it("rejects an overweight load but allows one within capacity", () => {
    const sh = { ...ship(s, "IMP-1003"), weight: "7000" }; // box truck, 7 t
    expect(fits(sh, truck(s, "CityBox 12"))?.code).toBe("cap"); // CityBox carries 6 t
    expect(fits({ ...sh, weight: "5000" }, truck(s, "CityBox 12"))).toBeNull();
  });
  it("blocks another region unless a written reason of 10+ characters is given", () => {
    const sh = ship(s, "IMP-1007"); // Chennai box truck
    const box = truck(s, "CityBox 12"); // Mumbai
    expect(fits(sh, box)?.code).toBe("region");
    expect(fits(sh, box, "short")?.code).toBe("region");
    expect(fits(sh, box, "Chennai fleet fully booked today")).toBeNull();
  });
});

describe("assignTruck and release", () => {
  it("assigns a matching truck and links both sides", () => {
    const r = assignTruck(fresh(), "IMP-1003", "s1", false, undefined, NOW); // CityBox 12, Mumbai, box truck
    expect(r.ok).toBe(true);
    const t = truck(r.state, "CityBox 12");
    expect(t.status).toBe("In use");
    expect(t.assign?.ref).toBe("IMP-1003");
    expect(ship(r.state, "IMP-1003").truckId).toBe("s1");
    expect(ship(r.state, "IMP-1003").history[0]!.e).toContain("Vehicle assigned: CityBox 12");
  });
  it("does not change the original state", () => {
    const s = fresh();
    assignTruck(s, "IMP-1003", "s1", false, undefined, NOW);
    expect(truck(s, "CityBox 12").status).toBe("Available");
    expect(ship(s, "IMP-1003").truckId).toBeUndefined();
  });
  it("refuses a truck in maintenance, one in use elsewhere, a delivered shipment and a mismatch", () => {
    const s = fresh();
    expect(assignTruck(s, "IMP-1005", "s4").msg).toContain("maintenance"); // FluidMax 30
    expect(assignTruck(s, "IMP-1003", "s0").msg).toContain("marked in use"); // Haul-X 40 is In use, no assignment
    expect(assignTruck(s, "IMP-1001", "s1").msg).toContain("already delivered");
    expect(assignTruck(s, "IMP-1005", "s1").code).toBe("type");
    expect(assignTruck(s, "NOPE", "s1").msg).toBe("Shipment not found.");
  });
  it("won't take a truck already assigned unless reassigning, and moves the link when forced", () => {
    const a = assignTruck(fresh(), "IMP-1003", "s1", false, undefined, NOW);
    expect(assignTruck(a.state, "EXP-2005", "s1").msg).toContain("Use Reassign");
    const b = assignTruck(a.state, "IMP-1003", "s7", false, undefined, NOW); // swap IMP-1003 to BoxMax 18 (Mundra): region mismatch
    expect(b.code).toBe("region");
    const c = assignTruck(a.state, "IMP-1003", "s7", false, "Mumbai fleet is fully booked", NOW);
    expect(c.ok).toBe(true);
    expect(truck(c.state, "CityBox 12").status).toBe("Available"); // old truck freed
    expect(truck(c.state, "CityBox 12").assign).toBeNull();
    expect(ship(c.state, "IMP-1003").truckId).toBe("s7");
  });
  it("releases from the truck and from the shipment", () => {
    const a = assignTruck(fresh(), "IMP-1003", "s1", false, undefined, NOW);
    const r1 = releaseTruck(a.state, "s1", undefined, NOW);
    expect(r1.ok).toBe(true);
    expect(ship(r1.state, "IMP-1003").truckId).toBe("");
    const r2 = releaseShipment(a.state, "IMP-1003", "changed plan", NOW);
    expect(truck(r2.state, "CityBox 12").status).toBe("Available");
    expect(releaseShipment(fresh(), "IMP-1003").ok).toBe(false);
  });
  it("suggests a free matching truck, preferring the shipment's region", () => {
    const s = fresh();
    expect(suggestTruck(s, "IMP-1007")).toBeNull(); // Chennai box truck: the free box trucks are in other regions, so none is suggested
    expect(suggestTruck(s, "IMP-1003")?.name).toBe("CityBox 12");
    expect(suggestTruck(s, "EXP-2005")).toBeNull(); // refrigerated, but the only free reefers are in Chennai and Kolkata, not JNPT
  });
});

describe("maintenance and drivers", () => {
  it("validates records and sets the truck to Maintenance when in progress", () => {
    const s = fresh();
    expect(addMaintenance(s, "s1", { date: "", type: "x", status: "Scheduled", notes: "", cost: "" }).msg).toContain("Choose a date.");
    const ok = addMaintenance(s, "s1", { date: "2026-12-30", type: "Repair", status: "In progress", notes: "", cost: "1200" }, NOW);
    expect(ok.ok).toBe(true);
    expect(truck(ok.state, "CityBox 12").status).toBe("Maintenance");
    const done = setMaintenance(ok.state, "s1", truck(ok.state, "CityBox 12").maint[0]!.id, "Done", NOW);
    expect(truck(done.state, "CityBox 12").status).toBe("Available");
  });
  it("blocks starting maintenance on an assigned truck", () => {
    const a = assignTruck(fresh(), "IMP-1003", "s1", false, undefined, NOW);
    expect(addMaintenance(a.state, "s1", { date: "2026-12-30", type: "Repair", status: "In progress", notes: "", cost: "" }).ok).toBe(false);
  });
  it("validates driver details", () => {
    expect(saveDriver(fresh(), "s1", "A", "abc", "").msg).toContain("valid phone");
    const r = saveDriver(fresh(), "s1", "Asha", "+91 98200 00000", "MH-01", NOW);
    expect(r.ok).toBe(true);
    expect(truck(r.state, "CityBox 12").driver.name).toBe("Asha");
  });
});

describe("shipment status and notes", () => {
  it("delivering releases the truck, sets the actual date and computes delay", () => {
    const a = assignTruck(fresh(), "IMP-1003", "s1", false, undefined, NOW);
    const r = setShipmentStatus(a.state, "IMP-1003", "Delivered", "signed", TODAY, NOW);
    expect(r.ok).toBe(true);
    const o = ship(r.state, "IMP-1003");
    expect(o.actual).toBe(TODAY);
    expect(o.delay).toBe(0); // ETA was two days ahead
    expect(o.truckId).toBe("");
    expect(truck(r.state, "CityBox 12").status).toBe("Available");
    expect(o.history[o.history.length - 1]!.e).toBe("Record created");
  });
  it("records the hold stage and rejects a no-op", () => {
    const r = setShipmentStatus(fresh(), "IMP-1003", "Held", "", TODAY, NOW);
    expect(ship(r.state, "IMP-1003").heldFrom).toBe("In transit");
    expect(setShipmentStatus(r.state, "IMP-1003", "Held", "", TODAY).ok).toBe(false);
  });
  it("adds notes and rejects empty ones", () => {
    expect(addNote(fresh(), "IMP-1003", "  ").ok).toBe(false);
    const r = addNote(fresh(), "IMP-1003", "Call the broker", NOW);
    expect(ship(r.state, "IMP-1003").notes).toHaveLength(1);
  });
});
