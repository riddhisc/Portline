export const PAGE_SIZES = [10, 20, 50, 100] as const;
export const DEFAULT_PAGE_SIZE = 20;

/** Page numbers to show (0-based), with null marking a gap. Always includes first, last and the neighbours of the current page. */
export function pageItems(current: number, count: number): Array<number | null> {
  if (count <= 7) return Array.from({ length: count }, (_, i) => i);
  const keep = new Set([0, count - 1, current - 1, current, current + 1]);
  if (current <= 2) [1, 2, 3].forEach((n) => keep.add(n));
  if (current >= count - 3) [count - 2, count - 3, count - 4].forEach((n) => keep.add(n));
  const nums = [...keep].filter((n) => n >= 0 && n < count).sort((a, b) => a - b);
  const out: Array<number | null> = [];
  nums.forEach((n, i) => {
    const gap = i ? n - nums[i - 1]! - 1 : 0;
    if (gap === 1) out.push(n - 1); // a gap of one page shows that page instead of "…"
    else if (gap > 1) out.push(null);
    out.push(n);
  });
  return out;
}

export function loadPageSize(): number {
  try {
    const v = Number(localStorage.getItem("pl-page-size"));
    return (PAGE_SIZES as readonly number[]).includes(v) ? v : DEFAULT_PAGE_SIZE;
  } catch {
    return DEFAULT_PAGE_SIZE;
  }
}
export function savePageSize(n: number) {
  try { localStorage.setItem("pl-page-size", String(n)); } catch { /* storage may be unavailable */ }
}
