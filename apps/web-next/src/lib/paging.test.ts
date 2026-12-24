import { describe, expect, it } from "vitest";
import { pageItems } from "./paging";

describe("pageItems", () => {
  it("shows every page when there are few", () => expect(pageItems(0, 5)).toEqual([0, 1, 2, 3, 4]));
  it("shows nothing extra for one page", () => expect(pageItems(0, 1)).toEqual([0]));
  it("collapses the middle of a long list", () => expect(pageItems(10, 30)).toEqual([0, null, 9, 10, 11, null, 29]));
  it("keeps the start together near the beginning", () => expect(pageItems(0, 30)).toEqual([0, 1, 2, 3, null, 29]));
  it("keeps the end together near the end", () => expect(pageItems(29, 30)).toEqual([0, null, 26, 27, 28, 29]));
  it("shows a single hidden page instead of an ellipsis", () => expect(pageItems(3, 13)).toEqual([0, 1, 2, 3, 4, null, 12]));
  it("never repeats pages, always includes the current one, and only collapses 2+ pages", () => {
    for (const count of [8, 9, 12, 40]) for (let c = 0; c < count; c++) {
      const items = pageItems(c, count);
      const nums = items.filter((x): x is number => x !== null);
      expect(new Set(nums).size).toBe(nums.length);
      expect(nums).toContain(c);
      expect(nums).toContain(0);
      expect(nums).toContain(count - 1);
      items.forEach((x, i) => { if (x === null) expect((items[i + 1] as number) - (items[i - 1] as number)).toBeGreaterThan(2); });
    }
  });
});
