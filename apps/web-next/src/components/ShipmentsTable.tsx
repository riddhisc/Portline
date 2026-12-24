"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { StatusPill } from "./StatusPill";
import { attentionTags, fmtDate, lateDays, nextStep } from "@/lib/domain";
import { STATUSES, type Shipment } from "@/lib/types";
import { DEFAULT_PAGE_SIZE, PAGE_SIZES, loadPageSize, pageItems, savePageSize } from "@/lib/paging";

const col = createColumnHelper<Shipment>();

export function ShipmentsTable({ rows, today, docKinds, onOpen }: { rows: Shipment[]; today: string; docKinds: Record<string, string[]>; onOpen: (ref: string) => void }) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const top = useRef<HTMLElement>(null);
  const moved = useRef(false);
  useEffect(() => setPageSize(loadPageSize()), []);
  const columns = useMemo(
    () => [
      col.accessor("ref", {
        header: "Reference",
        cell: (c) => (
          <button type="button" onClick={() => onOpen(c.getValue())} aria-label={`Open shipment ${c.getValue()}`} className="font-bold underline-offset-2 hover:text-accentink hover:underline">{c.getValue()}</button>
        ),
      }),
      col.accessor("cust", {
        header: "Customer",
        cell: (c) => (
          <>
            {c.getValue()}
            <small className="block text-xs text-muted">{c.row.original.cargo}</small>
          </>
        ),
      }),
      col.display({
        id: "route",
        header: "Route",
        cell: (c) => (
          <>
            {c.row.original.origin} → {c.row.original.dest}
            <small className="block text-xs text-muted">{c.row.original.port}</small>
          </>
        ),
      }),
      col.accessor("type", {
        header: "Type",
        cell: (c) => <span className="rounded-md border border-line px-2 py-0.5 text-xs text-muted">{c.getValue()}</span>,
      }),
      col.accessor("status", {
        header: "Status",
        sortingFn: (a, b) => STATUSES.indexOf(a.original.status) - STATUSES.indexOf(b.original.status),
        cell: (c) => <StatusPill status={c.getValue()} />,
      }),
      col.accessor((o) => o.eta ?? "", {
        id: "eta",
        header: "ETA",
        cell: (c) => {
          const o = c.row.original;
          return <span className={`whitespace-nowrap ${lateDays(o, today) ? "font-semibold" : ""}`} style={lateDays(o, today) ? { color: "var(--bad)" } : undefined}>{fmtDate(o.eta)}</span>;
        },
      }),
      col.display({
        id: "next",
        header: "Next step",
        enableSorting: false,
        cell: (c) => {
          const o = c.row.original;
          const tags = attentionTags(o, today, docKinds);
          const text = nextStep(o, today, docKinds);
          return (
            <div className="flex flex-col items-start gap-1.5">
              {tags.length > 0 && (
                <span className="flex flex-wrap gap-1.5">
                  {tags.map((t) => <b key={t.label} className={`tag ${t.tone === "bad" ? "tag-bad" : "tag-warn"}`}>{t.label}</b>)}
                </span>
              )}
              <span className={`line-clamp-2 leading-snug ${tags.length ? "text-ink" : "text-muted"}`} title={text}>{text}</span>
            </div>
          );
        },
      }),
    ],
    [today, docKinds, onOpen],
  );

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: DEFAULT_PAGE_SIZE } },
    autoResetPageIndex: true,
  });

  useEffect(() => table.setPageSize(pageSize), [pageSize, table]);
  const { pageIndex } = table.getState().pagination;
  const total = rows.length;
  const pages = table.getPageCount();
  const from = total ? pageIndex * pageSize + 1 : 0;
  const to = Math.min(total, (pageIndex + 1) * pageSize);
  // After the person changes page, bring the top of the table back into view (not on first load).
  useEffect(() => {
    if (!moved.current) return;
    top.current?.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [pageIndex, pageSize]);
  const go = (n: number) => { moved.current = true; table.setPageIndex(n); };

  return (
    <section ref={top} className="box min-w-0 scroll-mt-20" aria-label="Shipments">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[920px] border-collapse text-[13.5px]">
          <thead>
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id} className="text-left text-xs uppercase tracking-wider text-muted">
                {hg.headers.map((h) => {
                  const sortable = h.column.getCanSort();
                  const dir = h.column.getIsSorted();
                  return (
                    <th key={h.id} scope="col" aria-sort={dir === "asc" ? "ascending" : dir === "desc" ? "descending" : undefined} className="px-2 pb-3 pt-1 font-medium">
                      {sortable ? (
                        <button type="button" onClick={h.column.getToggleSortingHandler()} className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-ink">
                          {flexRender(h.column.columnDef.header, h.getContext())}
                          <span aria-hidden="true">{dir === "asc" ? "↑" : dir === "desc" ? "↓" : ""}</span>
                        </button>
                      ) : (
                        flexRender(h.column.columnDef.header, h.getContext())
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((r) => (
              <tr key={r.id} className="cursor-pointer border-t border-line align-top hover:bg-line/40" onClick={(e) => { if (!(e.target as HTMLElement).closest("button")) onOpen(r.original.ref); }}>
                {r.getVisibleCells().map((c) => (
                  <td key={c.id} className="px-2 py-3.5">{flexRender(c.column.columnDef.cell, c.getContext())}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {total === 0 && <p className="py-6 text-sm text-muted">No shipments match these filters.</p>}
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-3 text-[13px] text-muted">
        <span role="status" aria-live="polite">{total ? `Showing ${from} to ${to} of ${total}` : "0 shipments"}</span>
        <label className="flex items-center gap-2">Rows per page
          <select
            className="rounded-lg border border-line bg-transparent px-2 py-1 text-ink"
            value={pageSize}
            onChange={(e) => { const n = Number(e.target.value); moved.current = true; setPageSize(n); savePageSize(n); table.setPageIndex(0); }}
          >
            {PAGE_SIZES.map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        {pages > 1 && (
          <nav aria-label="Pages" className="flex flex-wrap items-center gap-1.5">
            <button type="button" className="pill-btn" disabled={!table.getCanPreviousPage()} onClick={() => go(pageIndex - 1)}>Previous</button>
            {pageItems(pageIndex, pages).map((n, i) =>
              n === null ? (
                <span key={`gap-${i}`} aria-hidden="true" className="px-1">…</span>
              ) : (
                <button key={n} type="button" className="pill-btn min-w-9 justify-center" aria-label={`Page ${n + 1}`} aria-current={n === pageIndex ? "page" : undefined} aria-pressed={n === pageIndex} onClick={() => go(n)}>{n + 1}</button>
              ),
            )}
            <button type="button" className="pill-btn" disabled={!table.getCanNextPage()} onClick={() => go(pageIndex + 1)}>Next</button>
          </nav>
        )}
      </div>
    </section>
  );
}
