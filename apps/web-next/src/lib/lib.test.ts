import { describe, expect, it } from "vitest";
import { MESSY_SAMPLE, importCsv, normPort, normStatus, parseCsv, parseDate } from "./csv";
import { lateDays, missingDocs, nextStep, attentionTags } from "./domain";
import { computeMetrics } from "./metrics";
import { seedShipments, demoShipments } from "./seed";
import { parseStored } from "./store";

const TODAY = "2026-12-22";
const NOW = "2026-12-22T10:00:00.000Z";

describe("parseCsv", () => {
  it("handles quotes, escaped quotes, CRLF and blank lines", () => {
    expect(parseCsv('a,b\r\n"x, y","he said ""hi"""\n\n1,2')).toEqual([["a", "b"], ["x, y", 'he said "hi"'], ["1", "2"]]);
  });
});

describe("parseDate", () => {
  it("reads ISO, day-first and written dates, and rejects nonsense", () => {
    expect(parseDate("2026-12-05")).toBe("2026-12-05");
    expect(parseDate("05/12/2026")).toBe("2026-12-05");
    expect(parseDate("5-12-26")).toBe("2026-12-05");
    expect(parseDate("32/13/2026")).toBeNull();
    expect(parseDate("")).toBeNull();
  });
});

describe("normalisers", () => {
  it("maps port and status spellings", () => {
    expect(normPort("Nhava Sheva")).toBe("JNPT");
    expect(normPort("Madras")).toBe("Chennai");
    expect(normPort("Dry Port X")).toBeNull();
    expect(normStatus("out for delivery")).toBe("Out for Delivery");
    expect(normStatus("cleared")).toBe("Customs");
    expect(normStatus("???")).toBe("Ordered");
  });
});

describe("importCsv", () => {
  const base = seedShipments(TODAY, NOW);
  it("imports the messy sample, skips duplicates and flags unclear rows", () => {
    const { report, added } = importCsv(MESSY_SAMPLE, base, TODAY, NOW);
    expect(report.error).toBeUndefined();
    expect(report.read).toBe(9);
    expect(report.duplicates).toBeGreaterThanOrEqual(2); // IMP-1003 exists; EXP-5004 repeats EXP-5003 after tidying
    expect(report.added).toBe(added.length);
    expect(report.added + report.duplicates + report.empty).toBe(report.read);
    expect(added.find((a) => a.ref === "IMP-5002")?.flags).toEqual(expect.arrayContaining(["Missing HS code", "Invalid date"]));
    expect(added.find((a) => a.ref === "EXP-5006")?.flags).toEqual(expect.arrayContaining(["Unknown port", "No date"]));
  });
  it("rejects a file with no recognisable header", () => {
    const r = importCsv("foo,bar\n1,2", base, TODAY, NOW);
    expect(r.report.error).toBe("header");
    expect(r.added).toHaveLength(0);
  });
  it("rejects a file with no data rows", () => {
    expect(importCsv("Shipment ID,Customer", base, TODAY, NOW).report.error).toBe("empty");
  });
  it("importing the same file twice adds nothing the second time", () => {
    const first = importCsv(MESSY_SAMPLE, base, TODAY, NOW);
    const second = importCsv(MESSY_SAMPLE, [...first.added, ...base], TODAY, NOW);
    expect(second.report.added).toBe(0);
  });
});

describe("shipment rules", () => {
  const rows = seedShipments(TODAY, NOW);
  const held = rows.find((r) => r.ref === "IMP-1004")!;
  it("counts late days only for open shipments past ETA", () => {
    expect(lateDays(held, TODAY)).toBe(2);
    expect(lateDays(rows.find((r) => r.ref === "IMP-1001")!, TODAY)).toBe(0);
  });
  it("lists missing documents by stage and clears them when uploaded", () => {
    expect(missingDocs(held, {})).toHaveLength(4);
    expect(missingDocs(held, { "IMP-1004": ["Commercial invoice", "Packing list", "Bill of lading", "Customs document"] })).toHaveLength(0);
    expect(missingDocs(rows.find((r) => r.ref === "IMP-1005")!, {})).toHaveLength(0); // Ordered: not due yet
  });
  it("tags and next step for a held, late shipment", () => {
    const tags = attentionTags(held, TODAY, {}).map((t) => t.label);
    expect(tags).toEqual(["Held", "Late 2 days", "4 documents missing"]);
    expect(nextStep(held, TODAY, {})).toContain("Customs hold");
  });
});

describe("computeMetrics", () => {
  it("matches the seed data", () => {
    const m = computeMetrics(seedShipments(TODAY, NOW), TODAY);
    expect(m.total).toBe(12);
    expect(m.imports).toBe(7);
    expect(m.exports).toBe(5);
    expect(m.delivered).toBe(3);
    expect(m.active).toBe(9);
    expect(m.held).toBe(1);
    expect(m.ontimePct).toBe(67);
    expect(m.attention[0]!.ref).toBe("IMP-1004"); // held first
  });
  it("filters by type and fills six months with demo data", () => {
    const all = [...demoShipments(TODAY, NOW), ...seedShipments(TODAY, NOW)];
    expect(computeMetrics(all, TODAY, "Export").imports).toBe(0);
    expect(computeMetrics(all, TODAY).monthly).toHaveLength(6);
    expect(computeMetrics(all, TODAY).total).toBe(36);
  });
  it("handles an empty list", () => {
    const m = computeMetrics([], TODAY);
    expect(m.total).toBe(0);
    expect(m.ontimePct).toBeNull();
  });
});

describe("parseStored", () => {
  it("keeps good records, fills defaults, drops broken ones", () => {
    const good = seedShipments(TODAY, NOW)[0];
    const json = JSON.stringify([good, { nope: true }, { ref: "X-1", status: "Not a status" }, { ref: "X-2", cust: "A", truckId: "t1" }]);
    const { rows, skipped } = parseStored(json);
    expect(skipped).toBe(2);
    expect(rows.map((r) => r.ref)).toEqual(["IMP-1001", "X-2"]);
    expect(rows[1]!.truckId).toBe("t1"); // fields from the old app pass through
    expect(rows[1]!.status).toBe("Ordered");
  });
});
