import { describe, expect, it } from "vitest";
import { CHAPTERS, barWidth, chapterByKey, matchTerm, type Block } from "./guide";

const ROUTES = ["/shipments/", "/fleet/", "/driver/", "/impact/", "/data/", "/outbox/", "/dashboard/"];
describe("guide content", () => {
  it("has unique chapter keys, each with a lead and content", () => {
    expect(new Set(CHAPTERS.map((c) => c.key)).size).toBe(CHAPTERS.length);
    CHAPTERS.forEach((c) => { expect(c.lead.length).toBeGreaterThan(10); expect(c.blocks.length).toBeGreaterThan(0); });
    expect(chapterByKey("nope")).toBeUndefined();
  });
  it("only links to pages that exist in the app", () => {
    const steps = CHAPTERS.flatMap((c) => c.blocks).filter((b): b is Extract<Block, { kind: "steps" }> => b.kind === "steps").flatMap((b) => b.steps);
    expect(steps.length).toBeGreaterThan(0);
    steps.forEach((s) => expect(ROUTES).toContain(s.href));
  });
  it("makes no unverified cost or integration claims", () => {
    const text = JSON.stringify(CHAPTERS);
    expect(text).not.toMatch(/\$\s?\d/);
    expect(text).toMatch(/not been verified end to end/);
  });
  it("scales corridor bars between 8 and 100 percent and keeps order", () => {
    expect(barWidth(1100, 1100)).toBe(100);
    expect(barWidth(45, 1100)).toBeGreaterThanOrEqual(8);
    expect(barWidth(140, 1100)).toBeLessThan(barWidth(350, 1100));
  });
  it("finds glossary terms by any part", () => {
    const t = { short: "Demurrage", long: "Port storage fee", text: "Charged by the port." };
    expect(matchTerm(t, "demur")).toBe(true);
    expect(matchTerm(t, "STORAGE")).toBe(true);
    expect(matchTerm(t, "zzz")).toBe(false);
    expect(matchTerm(t, "  ")).toBe(true);
  });
});

import { TOUR } from "./tour";
describe("tour", () => {
  it("only points at pages that exist and has unique titles", () => {
    const routes = ["/", ...ROUTES, "/guide/"];
    TOUR.forEach((s) => expect(routes).toContain(s.href));
    expect(new Set(TOUR.map((s) => s.title)).size).toBe(TOUR.length);
  });
});
