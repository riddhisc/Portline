import { describe, expect, it } from "vitest";
import { MESSY_SAMPLE, TEMPLATE_CSV } from "./csv";
import { autoMap, mismatch, pick, readTable, review, safeCell, shipmentRows, summaryRows, toCsv, toShipments, MAX_ROWS } from "./dataCentre";
import { seedShipments } from "./seed";

const read = (t: string) => {
  const r = readTable("x.csv", t.length, t);
  if (!r.ok) throw new Error(r.message);
  return r.table;
};

describe("readTable", () => {
  it("refuses non-csv, oversize, empty and too many rows", () => {
    expect(readTable("a.xlsx", 10, "a,b\n1,2").ok).toBe(false);
    expect(readTable("a.csv", 16 * 1024 * 1024, "a,b\n1,2").ok).toBe(false);
    expect(readTable("a.csv", 5, "a,b").ok).toBe(false);
    expect(readTable("a.csv", 5, "a\n" + "1\n".repeat(MAX_ROWS + 1)).ok).toBe(false);
  });
  it("strips a byte-order mark from the header", () => {
    expect(read("\ufeffCustomer,Port\nA,JNPT").hdr[0]).toBe("Customer");
  });
});

describe("autoMap / mismatch", () => {
  it("recognises the template and the messy sample", () => {
    expect(mismatch(autoMap(read(TEMPLATE_CSV).hdr))).toBe(false);
    expect(mismatch(autoMap(read(MESSY_SAMPLE).hdr))).toBe(false);
  });
  it("flags a file with no Customer column", () => {
    expect(mismatch(autoMap(["Foo", "Bar", "Port"]))).toBe(true);
  });
});

describe("review", () => {
  const t = read(MESSY_SAMPLE);
  const rv = review(t, autoMap(t.hdr), [], "2026-12-10");
  it("classifies every row once", () => {
    const c = rv.counts;
    expect(c.ok + c.warn + c.err + c.dup).toBe(t.data.length);
  });
  it("marks missing customer as an error and never imports it", () => {
    const tt = read("Customer,Port\n,JNPT\nAcme,JNPT");
    const r = review(tt, autoMap(tt.hdr), [], "2026-12-10");
    expect(r.items[0]!.cls).toBe("err");
    expect(pick(r.items, { skipDups: false, includeWarn: true }).map((x) => x.row.cust)).toEqual(["Acme"]);
  });
  it("detects duplicates of existing shipments and within the file", () => {
    const existing = seedShipments("2026-12-10");
    const first = existing[0]!;
    const tt = read(`Shipment ID,Customer\n${first.ref},X\nNEW-1,Y\nNEW-1,Z`);
    const r = review(tt, autoMap(tt.hdr), existing, "2026-12-10");
    expect(r.items.map((x) => x.dup)).toEqual([true, false, true]);
  });
  it("honours the warning switch", () => {
    const withWarn = rv.items.filter((x) => x.cls === "warn").length;
    expect(withWarn).toBeGreaterThan(0);
    const all = pick(rv.items, { skipDups: true, includeWarn: true }).length;
    const strict = pick(rv.items, { skipDups: true, includeWarn: false }).length;
    expect(all - strict).toBe(withWarn);
  });
  it("gives imported references that clash a -2 suffix", () => {
    const existing = seedShipments("2026-12-10");
    const tt = read(`Shipment ID,Customer,Goods\n${existing[0]!.ref},Someone,Different goods`);
    const r = review(tt, autoMap(tt.hdr), existing, "2026-12-10");
    const out = toShipments(pick(r.items, { skipDups: false, includeWarn: true }), existing, "2026-12-10T00:00:00Z");
    expect(out[0]!.ref).toBe(existing[0]!.ref + "-2");
  });
});

describe("export", () => {
  it("quotes commas, quotes and newlines and starts with a BOM", () => {
    const s = toCsv([["a,b", 'say "hi"', "x\ny", 3]]);
    expect(s).toBe('\ufeff"a,b","say ""hi""","x\ny",3');
  });
  it("neutralises formula-looking cells", () => {
    expect(safeCell("=SUM(A1)")).toBe("'=SUM(A1)");
    expect(safeCell("@cmd")).toBe("'@cmd");
    expect(safeCell("Acme")).toBe("Acme");
    const rows = seedShipments("2026-12-10");
    rows[0]!.cust = "=HYPERLINK(\"x\")";
    expect(shipmentRows(rows)[1]![1]).toBe("'=HYPERLINK(\"x\")");
  });
  it("summary totals match the rows", () => {
    const rows = seedShipments("2026-12-10");
    const s = summaryRows(rows, "2026-12-10");
    expect(s[1]).toEqual(["Total shipments", rows.length]);
  });
});
