"use client";

import { useRef, useState } from "react";
import type { UseMutationResult } from "@tanstack/react-query";
import { MESSY_SAMPLE, type ImportReport } from "@/lib/csv";

type Props = {
  importFile: UseMutationResult<{ report: ImportReport; saved: boolean; error?: string }, Error, string>;
  demo: boolean;
  onUndo: () => boolean;
  onReset: () => boolean;
};

const MAX_BYTES = 2 * 1024 * 1024;

export function ImportCard({ importFile, onUndo, onReset, demo }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [note, setNote] = useState("");

  const run = (text: string) =>
    importFile.mutate(text, {
      onSuccess: (r) => {
        setReport(r.error ? null : r.report);
        setNote(r.error ?? (r.saved ? "" : "Your changes could not be saved in this browser (storage may be full or blocked)."));
      },
      onError: () => {
        setReport(null);
        setNote("The import failed. Check your connection and try again.");
      },
    });

  const onFile = async (f: File | undefined) => {
    if (!f) return;
    setNote("");
    if (!/\.csv$/i.test(f.name) && !/csv|text\/plain/.test(f.type)) {
      setReport(null);
      setNote("This file was not imported. Choose a .csv file.");
      return;
    }
    if (f.size > MAX_BYTES) {
      setReport(null);
      setNote("This file was not imported. It is larger than 2 MB.");
      return;
    }
    run(await f.text());
    if (input.current) input.current.value = "";
  };

  return (
    <section className="box min-w-0" aria-labelledby="imp-h">
      <div className="flex gap-4">
        <span className="grid h-10 w-10 flex-none place-items-center rounded-[10px] text-accentink" style={{ background: "color-mix(in srgb, var(--accent) 12%, transparent)" }} aria-hidden="true">
          <svg viewBox="0 0 24 24" className="h-[21px] w-[21px]" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 16V4M7 9l5-5 5 5" />
            <path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
          </svg>
        </span>
        <div>
          <h2 id="imp-h" className="text-base font-bold">Import shipments from a file</h2>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted">
            Upload a CSV with columns like shipment ID, customer, port, goods, HS code, vehicle, date and status. Column names, dates, ports and duplicates are cleaned automatically, and anything unclear is flagged for review.
          </p>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-dashed border-line pt-4">
        <label className="pill-btn cursor-pointer !border-accent !text-accentink">
          Choose CSV file
          <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" aria-label="Choose a CSV file" onChange={(e) => void onFile(e.target.files?.[0])} />
        </label>
        <button type="button" className="pill-solid" onClick={() => run(MESSY_SAMPLE)}>Try a messy sample</button>
        {demo && <button type="button" className="pill-btn" onClick={() => { setReport(null); setNote(onReset() ? "" : "Could not save."); }}>Reset demo data</button>}
        {demo && report && report.added > 0 && (
          <button type="button" className="pill-btn" onClick={() => { onUndo(); setReport(null); setNote("Last import undone. Your earlier shipments are restored."); }}>Undo last import</button>
        )}
      </div>
      <div aria-live="polite">
        {note && <p role="status" className="mt-3 text-sm" style={{ color: "var(--bad)" }}>{note}</p>}
        {report && <ReportView r={report} />}
      </div>
    </section>
  );
}

function ReportView({ r }: { r: ImportReport }) {
  if (r.error === "empty") return <p role="alert" className="mt-3 text-sm" style={{ color: "var(--bad)" }}>No rows found. Check the file has a header row and at least one data row.</p>;
  if (r.error === "header")
    return (
      <p role="alert" className="mt-3 text-sm" style={{ color: "var(--bad)" }}>
        This file was not imported. The first row must be a header row with columns like Shipment ID, Customer, Port, Goods, HS code, Vehicle, Date and Status. Columns found: {r.headers?.length ? r.headers.join(", ") : "none"}.
      </p>
    );
  const skipped = r.duplicates + r.empty;
  return (
    <div className="mt-4">
      <p role="status" className="text-sm" style={{ color: r.added ? "var(--accent-ink)" : "var(--bad)" }}>
        <b>{r.added ? `Imported ${r.added} of ${r.read} row${r.read > 1 ? "s" : ""}.` : "Nothing was imported."}</b>{" "}
        {skipped ? `${skipped} skipped (${[r.duplicates && `${r.duplicates} already in the list`, r.empty && `${r.empty} empty`].filter(Boolean).join(", ")}). ` : ""}
        {r.review ? `${r.review} need review.` : ""}
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
        {([["Rows read", r.read], ["Added", r.added], ["Duplicates removed", r.duplicates], ["Values tidied", r.tidied], ["Need review", r.review]] as const).map(([k, v]) => (
          <div key={k} className="rounded-xl border border-line px-4 py-3">
            <dd className="text-2xl font-bold">{v}</dd>
            <dt className="text-[13px] text-muted">{k}</dt>
          </div>
        ))}
      </dl>
      {r.lines.length > 0 && (
        <ul className="mt-3 divide-y divide-line text-sm text-muted">
          {r.lines.slice(0, 10).map((l) => <li key={l} className="py-2">{l}</li>)}
        </ul>
      )}
    </div>
  );
}
