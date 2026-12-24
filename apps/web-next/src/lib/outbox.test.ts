import { describe, expect, it } from "vitest";
import { cleanSupply, missingFields } from "./outbox";

describe("missingFields", () => {
  it("lists only the empty required values", () => {
    expect(missingFields("job.created", { data: { job_ref: "J1", customer_name: "A", type: "Import", origin: "", destination: null, port: "JNPT" } })).toEqual(["origin", "destination"]);
  });
  it("treats a missing data object as everything missing", () => expect(missingFields("delivery.completed", {})).toEqual(["delivered_at", "received_by"]));
  it("returns nothing for an event type with no required fields", () => expect(missingFields("something.else", {})).toEqual([]));
});

describe("cleanSupply", () => {
  it("trims and accepts real values", () => expect(cleanSupply(["origin"], { origin: "  Pune " })).toEqual({ ok: true, supply: { origin: "Pune" } }));
  it("refuses blanks", () => expect(cleanSupply(["origin", "destination"], { origin: "Pune", destination: "  " }).ok).toBe(false));
  it("refuses multi-line and over-long values", () => {
    expect(cleanSupply(["a"], { a: "x\ny" }).ok).toBe(false);
    expect(cleanSupply(["a"], { a: "x".repeat(256) }).ok).toBe(false);
  });
});
