"use client";

import { useMemo, useState } from "react";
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

const col = createColumnHelper<Shipment>();
const PAGE_SIZE = 20;

export function ShipmentsTable({ rows, today, docKinds, onOpen }: { rows: Shipment[]; today: string; docKinds: Record<string, string[]>; onOpen: (ref: string) => void }) {
  const [sorting, setSorting] = useState<SortingState>([]);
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
    initialState: { pagination: { pageSize: PAGE_SIZE } },
    autoResetPageIndex: true,
  });

  const { pageIndex } = table.getState().pagination;
  const total = rows.length;
  const from = total ? pageIndex * PAGE_SIZE + 1 : 0;
  const to = Math.min(total, (pageIndex + 1) * PAGE_SIZE);

  return (
    <section className="box min-w-0" aria-label="Shipments">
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
      <div className="mt-3 flex items-center justify-between gap-3 text-[13px] text-muted">
        <span role="status">{total ? `Showing ${from} to ${to} of ${total}` : "0 shipments"}</span>
        {table.getPageCount() > 1 && (
          <span className="flex gap-2">
            <button type="button" className="pill-btn" disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()}>Previous</button>
            <button type="button" className="pill-btn" disabled={!table.getCanNextPage()} onClick={() => table.nextPage()}>Next</button>
          </span>
        )}
      </div>
    </section>
  );
}
