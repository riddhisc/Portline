"use client";

import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { MESSY_SAMPLE, TEMPLATE_CSV } from "@/lib/csv";
import { FIELDS, autoMap, matched, mismatch, pick, readTable, review, toShipments, type ColumnMap, type Review, type Table } from "@/lib/dataCentre";
import { downloadText } from "@/lib/download";
import { todayISO } from "@/lib/domain";
import type { useShipments } from "@/lib/useShipments";
import { Field, fieldCls } from "../Modal";

type S = ReturnType<typeof useShipments>;
const STEPS = ["Upload", "Match columns", "Review", "Done"];
const CLS_LABEL = { ok: "Ready", warn: "Warning", err: "Error", dup: "Duplicate" } as const;
const CLS_COLOR = { ok: "var(--accent-ink)", warn: "var(--warn)", err: "var(--bad)", dup: "var(--muted)" } as const;

export function ImportWizard({ s }: { s: S }) {
  const [step, setStep] = useState(1);
  const [fname, setFname] = useState("");
  const [table, setTable] = useState<Table | null>(null);
  const [map, setMap] = useState<ColumnMap | null>(null);
  const [rv, setRv] = useState<Review | null>(null);
  const [skipDups, setSkipDups] = useState(true);
  const [includeWarn, setIncludeWarn] = useState(true);
  const [msg, setMsg] = useState("");
  const [bad, setBad] = useState(false);
  const [needTemplate, setNeedTemplate] = useState(false);
  const [done, setDone] = useState<{ added: number; dup: number; err: number; warnSkipped: number } | null>(null);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const demo = s.mode === "demo";

  const say = (t: string, isBad = true) => {
    setMsg(t);
    setBad(isBad);
  };
  const load = (name: string, t: Table) => {
    const m = autoMap(t.hdr);
    setFname(name);
    setTable(t);
    setMap(m);
    setNeedTemplate(mismatch(m));
    setStep(2);
    say("");
  };
  const take = async (f: File | undefined) => {
    if (!f) return;
    const r = readTable(f.name, f.size, await f.text());
    if (!r.ok) return say(r.message);
    load(f.name, r.table);
    if (input.current) input.current.value = "";
  };
  const sample = () => {
    const r = readTable("sample.csv", MESSY_SAMPLE.length, MESSY_SAMPLE);
    if (r.ok) load("messy sample", r.table);
  };
  const check = () => {
    if (!table || !map) return;
    if (map.cust < 0) return say("Match the Customer column first. It is required.");
    say("");
    setRv(review(table, map, s.rows, todayISO()));
    setStep(3);
  };
  const chosen = useMemo(() => (rv ? pick(rv.items, { skipDups, includeWarn }) : []), [rv, skipDups, includeWarn]);
  const run = async () => {
    if (!rv) return;
    const added = toShipments(chosen, s.rows, new Date().toISOString());
    try {
      const r = await s.addRows.mutateAsync(added);
      if (r.error) return say(r.error);
      if (!r.saved) return say("Your changes could not be saved in this browser (storage may be full or blocked).");
    } catch {
      return say("The import failed. Check your connection and try again.");
    }
    const c = rv.counts;
    setDone({ added: added.length, dup: skipDups ? c.dup : 0, err: c.err, warnSkipped: includeWarn ? 0 : c.warn });
    say("");
    setStep(4);
  };
  const restart = () => {
    setStep(1); setTable(null); setMap(null); setRv(null); setDone(null); setNeedTemplate(false); say("");
  };
  const undo = () => {
    if (s.undoImport()) {
      restart();
      say("Last import undone. Your earlier shipments are restored.", false);
    } else say("Nothing to undo.");
  };

  return (
    <div>
      <ol className="mb-6 flex flex-wrap gap-2 text-sm" aria-label="Import steps">
        {STEPS.map((t, i) => (
          <li key={t} aria-current={step === i + 1 ? "step" : undefined} className="flex items-center gap-2 rounded-full border px-3 py-1.5" style={{ borderColor: step === i + 1 ? "var(--accent)" : "var(--line)", color: step >= i + 1 ? "var(--ink)" : "var(--muted)" }}>
            <i className="grid h-5 w-5 place-items-center rounded-full text-[11px] not-italic" style={{ background: step > i + 1 ? "var(--accent)" : "transparent", color: step > i + 1 ? "var(--bg)" : "inherit", border: step > i + 1 ? "none" : "1px solid currentColor" }}>{step > i + 1 ? "✓" : i + 1}</i>
            {t}
          </li>
        ))}
      </ol>
      {msg && <p role={bad ? "alert" : "status"} className="mb-4 text-sm" style={{ color: bad ? "var(--warn)" : "var(--accent-ink)" }}>{msg}</p>}

      {step === 1 && (
        <div className="grid gap-3 lg:grid-cols-2">
          <section className="box min-w-0">
            <h2 className="text-base font-bold">Upload a file</h2>
            <p className="mt-1 mb-4 text-sm text-muted">Drop a CSV file here. You preview the data and check the column match before anything is saved.</p>
            <label
              className="flex cursor-pointer flex-col items-center gap-1 rounded-2xl border-2 border-dashed px-4 py-8 text-center transition-colors hover:border-accent"
              style={{ borderColor: over ? "var(--accent)" : "var(--line)" }}
              onDragOver={(e) => { e.preventDefault(); setOver(true); }}
              onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); void take(e.dataTransfer.files[0]); }}
            >
              <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" aria-label="Choose a CSV file" onChange={(e) => void take(e.target.files?.[0])} />
              <b>Drag a file here</b>
              <span className="text-[13px] text-muted">CSV, up to 15 MB and 50,000 rows</span>
              <span className="pill-btn mt-3 !border-accent !text-accentink">Browse files</span>
            </label>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button type="button" className="pill-solid" onClick={sample}>Try the messy sample</button>
              <span className="text-[13px] text-muted">See how cleaning and review work</span>
            </div>
            <p className="mt-4 text-[13px] text-muted">Excel files are not read here yet. In Excel, choose Save As, then CSV.</p>
          </section>
          <section className="box min-w-0">
            <h2 className="text-base font-bold">Start from our template</h2>
            <p className="mt-1 text-sm text-muted">Download a file with the right column names, fill in your rows and upload it. Nothing needs matching by hand.</p>
            <ul className="my-4 grid gap-1 text-sm text-muted sm:grid-cols-2" aria-label="Template columns">
              {FIELDS.map(([k, label]) => <li key={k}>{label}{k === "cust" ? " (required)" : ""}</li>)}
            </ul>
            <button type="button" className="pill-btn" onClick={() => downloadText("portline-import-template.csv", "\ufeff" + TEMPLATE_CSV)}>Download CSV template</button>
            <h3 className="mt-5 text-sm font-bold">What we check</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">
              <li>The file type, size and row count</li>
              <li>That a Customer column is present</li>
              <li>Dates, ports, vehicle types and duplicate rows</li>
              <li>Rows you can review and skip before saving</li>
            </ul>
          </section>
        </div>
      )}

      {step === 2 && table && map && (
        <div className="flex min-w-0 flex-col gap-3">
          {needTemplate && (
            <section role="alert" className="box" style={{ borderColor: "var(--warn)" }}>
              <h2 className="text-base font-bold">This file does not match the template</h2>
              <p className="mt-1 text-sm text-muted">
                {map.cust < 0 ? "The required column Customer was not found." : `Only ${matched(map)} of our columns were recognised.`} Nothing has been imported. Columns in your file: {table.hdr.filter(Boolean).join(", ") || "none"}.
              </p>
              <p className="mt-2 text-sm text-muted">Download the template, paste your data under its column names and upload it again, or match the columns by hand below.</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="pill-btn" onClick={() => downloadText("portline-import-template.csv", "\ufeff" + TEMPLATE_CSV)}>Download CSV template</button>
                <button type="button" className="pill-btn" onClick={restart}>Choose another file</button>
              </div>
            </section>
          )}
          <section className="box min-w-0">
            <h2 className="text-base font-bold">Preview</h2>
            <p className="mt-1 mb-3 text-sm text-muted">{fname}: {table.data.length} rows found. First 5 shown.</p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13px]">
                <thead><tr>{table.hdr.map((h, i) => <th key={i} className="whitespace-nowrap border-b border-line px-2 py-2 text-muted">{h}</th>)}</tr></thead>
                <tbody>{table.data.slice(0, 5).map((r, i) => <tr key={i}>{table.hdr.map((_, j) => <td key={j} className="whitespace-nowrap border-b border-line px-2 py-2">{r[j]}</td>)}</tr>)}</tbody>
              </table>
            </div>
          </section>
          <section className="box min-w-0">
            <h2 className="text-base font-bold">Match your columns</h2>
            <p className="mt-1 mb-3 text-sm text-muted">We matched what we could ({matched(map)} of {FIELDS.length}). Change any that look wrong.</p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {FIELDS.map(([k, label]) => (
                <Field key={k} id={`map-${k}`} label={k === "cust" ? `${label} (required)` : label}>
                  <select id={`map-${k}`} className={fieldCls} value={map[k]} onChange={(e) => { const m = { ...map, [k]: Number(e.target.value) }; setMap(m); setNeedTemplate(false); }}>
                    <option value={-1}>Not in my file</option>
                    {table.hdr.map((h, i) => <option key={i} value={i}>{h || `Column ${i + 1}`}</option>)}
                  </select>
                </Field>
              ))}
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" className="pill-btn" onClick={restart}>Back</button>
              <button type="button" className="pill-solid" onClick={check}>Check my data</button>
            </div>
          </section>
        </div>
      )}

      {step === 3 && rv && (
        <div className="flex min-w-0 flex-col gap-3">
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {([["Rows", rv.items.length], ["Ready", rv.counts.ok], ["Warnings", rv.counts.warn], ["Errors (not imported)", rv.counts.err], ["Duplicates", rv.counts.dup]] as const).map(([k, v]) => (
              <div key={k} className="box !p-4"><dd className="font-display text-[28px] leading-none">{v}</dd><dt className="mt-2 text-[13.5px] text-muted">{k}</dt></div>
            ))}
          </dl>
          <section className="box min-w-0">
            <h2 className="text-base font-bold">Review</h2>
            <div className="mt-3 grid gap-2 text-sm">
              <label className="flex items-center gap-2"><input type="checkbox" checked={skipDups} onChange={(e) => setSkipDups(e.target.checked)} /> Skip duplicates</label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={includeWarn} onChange={(e) => setIncludeWarn(e.target.checked)} /> Import rows with warnings (they are flagged for review)</label>
            </div>
            <div className="mt-3 max-h-[380px] overflow-auto">
              <table className="w-full text-left text-[13px]">
                <thead className="sticky top-0 bg-card"><tr>{["Row", "Shipment ID", "Customer", "Result", "Notes"].map((h) => <th key={h} className="border-b border-line px-2 py-2 text-muted">{h}</th>)}</tr></thead>
                <tbody>
                  {rv.items.slice(0, 300).map((x) => (
                    <tr key={x.n}>
                      <td className="border-b border-line px-2 py-2">{x.n}</td>
                      <td className="border-b border-line px-2 py-2">{x.row.ref}</td>
                      <td className="border-b border-line px-2 py-2">{x.row.cust}</td>
                      <td className="border-b border-line px-2 py-2 font-semibold" style={{ color: CLS_COLOR[x.cls] }}>{CLS_LABEL[x.cls]}</td>
                      <td className="border-b border-line px-2 py-2 text-muted">{[...x.errors, ...(x.dup ? ["Already exists"] : []), ...x.warnings].join(", ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {rv.items.length > 300 && <p className="mt-2 text-[13px] text-muted">Showing the first 300 of {rv.items.length} rows. All rows are checked.</p>}
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <button type="button" className="pill-btn" onClick={() => setStep(2)}>Back</button>
              <button type="button" className="pill-solid" disabled={!chosen.length || s.addRows.isPending} onClick={() => void run()}>
                {s.addRows.isPending ? "Saving…" : `Import ${chosen.length} shipment${chosen.length === 1 ? "" : "s"}`}
              </button>
            </div>
          </section>
        </div>
      )}

      {step === 4 && done && (
        <section className="box" role="status">
          <h2 className="text-base font-bold">Import complete</h2>
          <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {([["Added", done.added], ["Duplicates skipped", done.dup], ["Errors skipped", done.err], ["Warnings skipped", done.warnSkipped]] as const).map(([k, v]) => (
              <div key={k} className="rounded-xl border border-line px-4 py-3"><dd className="text-2xl font-bold">{v}</dd><dt className="text-[13px] text-muted">{k}</dt></div>
            ))}
          </dl>
          <p className="mt-3 text-sm text-muted">{demo ? "Saved in this browser. You can undo this import." : "Saved to the Portline server."} Rows with warnings are flagged on the Shipments page.</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link className="pill-solid" href="/shipments/">View shipments</Link>
            <button type="button" className="pill-btn" onClick={restart}>Import another file</button>
            {demo && <button type="button" className="pill-btn" onClick={undo}>Undo this import</button>}
          </div>
        </section>
      )}
    </div>
  );
}

