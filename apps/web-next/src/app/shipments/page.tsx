"use client";

import { useMemo, useState } from "react";
import { PageHead } from "@/components/PageHead";
import { ImportCard } from "@/components/ImportCard";
import { ShipmentFilters, NO_FILTERS, type Filters } from "@/components/ShipmentFilters";
import { ShipmentsTable } from "@/components/ShipmentsTable";
import { useShipments } from "@/lib/useShipments";
import { useFleet } from "@/lib/useFleet";
import { LoadError, ReadOnlyBanner, WriteZone } from "@/components/Status";
import { ShipmentDialog } from "@/components/ShipmentDialog";
import { PickupsPanel } from "@/components/PickupsPanel";
import { needsAttention, lateDays, todayISO } from "@/lib/domain";

export default function ShipmentsPage() {
  const s = useShipments();
  const fleet = useFleet();
  const [openRef, setOpenRef] = useState<string | null>(null);
  const [f, setF] = useState<Filters>(NO_FILTERS);
  const today = useMemo(() => todayISO(), []);

  const list = useMemo(() => {
    const q = f.q.trim().toLowerCase();
    return s.rows.filter(
      (o) =>
        (f.type === "All" || o.type === f.type) &&
        (f.status === "All" || o.status === f.status) &&
        (f.region === "All" || (o.region ?? "Unassigned") === f.region) &&
        (!f.attention || (o.status !== "Delivered" && needsAttention(o, today, s.docKinds))) &&
        (!q || `${o.ref} ${o.cust} ${o.cargo} ${o.port} ${o.origin} ${o.dest}`.toLowerCase().includes(q)),
    );
  }, [s.rows, s.docKinds, f, today]);

  const kpis = useMemo(() => {
    const open = s.rows.filter((o) => o.status !== "Delivered");
    const done = s.rows.filter((o) => o.status === "Delivered");
    return [
      ["Active shipments", open.length],
      ["In transit", s.rows.filter((o) => o.status === "In transit").length],
      ["Need attention", open.filter((o) => needsAttention(o, today, s.docKinds)).length],
      ["Past ETA", open.filter((o) => lateDays(o, today) > 0).length],
      ["On-time delivery", done.length ? `${Math.round((done.filter((o) => !(o.delay > 0)).length / done.length) * 100)}%` : "—"],
    ] as const;
  }, [s.rows, s.docKinds, today]);

  return (
    <>
      <PageHead
        eyebrow="Shipments"
        title="Every order, one clear view"
        intro="Track imports and exports from order to delivery. Late or held shipments are flagged with a suggested next step."
      />
      <ReadOnlyBanner />
      {s.error && <div className="mb-4"><LoadError message={s.error} onRetry={s.retry} /></div>}
      {s.skipped > 0 && (
        <p role="alert" className="mb-4 text-sm" style={{ color: "var(--bad)" }}>
          {s.skipped} saved record{s.skipped > 1 ? "s" : ""} could not be read and {s.skipped > 1 ? "were" : "was"} left out.
        </p>
      )}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {kpis.map(([label, value]) => (
          <div key={label} className="box !p-4">
            <b className="block font-display text-[28px] leading-none">{value}</b>
            <span className="mt-2 block text-[13.5px] text-muted">{label}</span>
          </div>
        ))}
      </div>
      <div className="mt-3 flex min-w-0 flex-col gap-3">
        <PickupsPanel rows={s.rows} fleet={fleet} onOpen={setOpenRef} />
        <WriteZone><ImportCard importFile={s.importFile} onUndo={s.undoImport} onReset={s.reset} demo={s.mode === "demo"} /></WriteZone>
        <ShipmentFilters f={f} onChange={setF} />
        {s.error ? null : s.loading ? <p className="box text-sm text-muted" role="status">Loading shipments…</p> : <ShipmentsTable rows={list} today={today} docKinds={s.docKinds} onOpen={setOpenRef} />}
      </div>
      <p className="mt-4 text-[13px] text-muted">{s.mode === "demo" ? "Demo data is saved in this browser only." : "Shipments come from the Portline server."}</p>
      {openRef && <ShipmentDialog refId={openRef} shipments={s.rows} fleet={fleet} onClose={() => setOpenRef(null)} />}
    </>
  );
}
