"use client";

import { useMemo, useState } from "react";
import { shipmentRows, summaryRows, toCsv } from "@/lib/dataCentre";
import { downloadText } from "@/lib/download";
import { todayISO } from "@/lib/domain";
import { STATUSES, type Shipment } from "@/lib/types";
import { Field, fieldCls } from "../Modal";

const SHOWN = 200;

export function ExportPanel({ rows }: { rows: Shipment[] }) {
  const [type, setType] = useState("All");
  const [status, setStatus] = useState("All");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [msg, setMsg] = useState("");
  const today = todayISO();

  const list = useMemo(() => {
    const t = q.trim().toLowerCase();
    return rows.filter((r) => (type === "All" || r.type === type) && (status === "All" || r.status === status) && (!t || `${r.ref} ${r.cust} ${r.cargo} ${r.port}`.toLowerCase().includes(t)));
  }, [rows, type, status, q]);
  const shown = list.slice(0, SHOWN);
  const picked = rows.filter((r) => sel.has(r.ref));

  const save = (label: string, data: Shipment[], report = false) => {
    if (!report && !data.length) return setMsg("Nothing to export. Change the filters or tick some shipments.");
    setMsg("");
    downloadText(`portline-${label}-${today}.csv`, toCsv(report ? summaryRows(rows, today) : shipmentRows(data)));
  };
  const toggle = (ref: string, on: boolean) => setSel((p) => { const n = new Set(p); if (on) n.add(ref); else n.delete(ref); return n; });
  const allShown = shown.length > 0 && shown.every((r) => sel.has(r.ref));

  return (
    <section className="box min-w-0">
      <h2 className="text-base font-bold">Choose what to export</h2>
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <Field id="xt" label="Type"><select id="xt" className={fieldCls} value={type} onChange={(e) => setType(e.target.value)}>{["All", "Import", "Export"].map((o) => <option key={o}>{o}</option>)}</select></Field>
        <Field id="xs" label="Status"><select id="xs" className={fieldCls} value={status} onChange={(e) => setStatus(e.target.value)}>{["All", ...STATUSES].map((o) => <option key={o}>{o}</option>)}</select></Field>
        <Field id="xq" label="Search"><input id="xq" className={fieldCls} value={q} placeholder="Shipment ID, customer, goods or port" onChange={(e) => setQ(e.target.value)} /></Field>
      </div>
      <div className="my-4 flex flex-wrap gap-2">
        <button type="button" className="pill-solid" onClick={() => save("all-shipments", rows)}>Export all ({rows.length})</button>
        <button type="button" className="pill-btn" onClick={() => save("filtered-shipments", list)}>Export filtered ({list.length})</button>
        <button type="button" className="pill-btn" onClick={() => save("selected-shipments", picked)}>Export selected ({picked.length})</button>
        <button type="button" className="pill-btn" onClick={() => save("report", rows, true)}>Download summary report</button>
      </div>
      {msg && <p role="alert" className="mb-3 text-sm" style={{ color: "var(--warn)" }}>{msg}</p>}
      <p className="mb-2 text-[13px] text-muted">Files are CSV and open in Excel. Cells that start with = + - or @ are marked so a spreadsheet will not run them as formulas.</p>
      <div className="max-h-[420px] overflow-auto">
        <table className="w-full text-left text-[13px]">
          <thead className="sticky top-0 bg-card">
            <tr>
              <th className="border-b border-line px-2 py-2"><input type="checkbox" aria-label="Select all shown" checked={allShown} onChange={(e) => setSel((p) => { const n = new Set(p); shown.forEach((r) => (e.target.checked ? n.add(r.ref) : n.delete(r.ref))); return n; })} /></th>
              {["Shipment ID", "Customer", "Type", "Status", "Port"].map((h) => <th key={h} className="border-b border-line px-2 py-2 text-muted">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.ref}>
                <td className="border-b border-line px-2 py-2"><input type="checkbox" aria-label={`Select ${r.ref}`} checked={sel.has(r.ref)} onChange={(e) => toggle(r.ref, e.target.checked)} /></td>
                <td className="border-b border-line px-2 py-2">{r.ref}</td><td className="border-b border-line px-2 py-2">{r.cust}</td>
                <td className="border-b border-line px-2 py-2">{r.type}</td><td className="border-b border-line px-2 py-2">{r.status}</td><td className="border-b border-line px-2 py-2">{r.port}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {list.length > SHOWN && <p className="mt-2 text-[13px] text-muted">Showing the first {SHOWN} of {list.length}. Export filtered includes all of them.</p>}
        {list.length === 0 && <p className="mt-2 text-sm text-muted">No shipments match these filters.</p>}
      </div>
    </section>
  );
}
