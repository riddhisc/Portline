"use client";

import { useState } from "react";
import { PageHead } from "@/components/PageHead";
import { ExportPanel } from "@/components/data/ExportPanel";
import { ImportWizard } from "@/components/data/ImportWizard";
import { LoadError, ReadOnlyBanner, WriteZone } from "@/components/Status";
import { useShipments } from "@/lib/useShipments";

export default function DataCentrePage() {
  const s = useShipments();
  const [tab, setTab] = useState<"imp" | "exp">("imp");
  return (
    <>
      <PageHead eyebrow="Data centre" title="Bring data in, take it out" intro="Import shipments from a CSV file with a preview and review before anything is saved, or export what you have." />
      <ReadOnlyBanner />
      {s.error && <div className="mb-4"><LoadError message={s.error} onRetry={s.retry} /></div>}
      <div className="mb-5 flex gap-2" role="group" aria-label="Data centre section">
        <button type="button" className="pill-btn" aria-pressed={tab === "imp"} onClick={() => setTab("imp")}>Import</button>
        <button type="button" className="pill-btn" aria-pressed={tab === "exp"} onClick={() => setTab("exp")}>Export</button>
      </div>
      {s.loading ? <p className="box text-sm text-muted" role="status">Loading shipments…</p> : tab === "imp" ? <WriteZone><ImportWizard s={s} /></WriteZone> : <ExportPanel rows={s.rows} />}
    </>
  );
}
