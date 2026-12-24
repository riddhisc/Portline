"use client";

import { useSession } from "@/lib/session";
import { useState } from "react";
import type { Shipment } from "@/lib/types";
import type { useFleet } from "@/lib/useFleet";

type Fleet = ReturnType<typeof useFleet>;
const SHOWN = 6;

/** Open imports with no vehicle yet. "Assign truck" picks the best free truck that fits type, load and region. */
export function PickupsPanel({ rows, fleet, onOpen }: { rows: Shipment[]; fleet: Fleet; onOpen: (ref: string) => void }) {
  const [msg, setMsg] = useState<{ text: string; bad: boolean } | null>(null);
  const [all, setAll] = useState(false);
  const { canWrite } = useSession();
  const waiting = rows.filter((o) => o.type === "Import" && o.status !== "Delivered" && !o.truckId);
  if (!waiting.length) return null;
  const list = all ? waiting : waiting.slice(0, SHOWN);
  return (
    <section className="box min-w-0" aria-labelledby="pk-h">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="pk-h" className="text-base font-bold">Imports waiting for a truck ({waiting.length})</h2>
        {fleet.loading && <span className="text-[13px] text-muted">Loading fleet…</span>}
      </div>
      {msg && <p role={msg.bad ? "alert" : "status"} className="mt-3 text-sm" style={{ color: msg.bad ? "var(--bad)" : "var(--accent-ink)" }}>{msg.text}</p>}
      <ul className="mt-3 grid gap-2.5 [grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr))]">
        {list.map((o) => (
          <li key={o.ref} className="flex items-center justify-between gap-3 rounded-xl border border-line px-3 py-2.5">
            <button type="button" className="min-w-0 text-left" onClick={() => onOpen(o.ref)}>
              <b className="block text-sm">{o.ref} <span className="font-normal">· {o.cust}</span></b>
              <small className="block truncate text-xs text-muted">{o.cargo} · {o.origin} → {o.dest}</small>
            </button>
            <button type="button" className="pill-btn flex-none" disabled={fleet.loading || !canWrite} onClick={async () => { const r = await fleet.autoAssign(o.ref); setMsg({ text: r.msg, bad: !r.ok }); }}>Assign truck</button>
          </li>
        ))}
      </ul>
      {waiting.length > SHOWN && (
        <button type="button" className="mt-3 text-[13px] text-muted underline hover:text-ink" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${waiting.length}`}</button>
      )}
    </section>
  );
}
