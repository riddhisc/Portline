"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHead } from "@/components/PageHead";
import { LoadError } from "@/components/Status";
import { useSession } from "@/lib/session";
import { cleanSupply, fieldLabel, missingFields } from "@/lib/outbox";

const FILTERS = [["All", "All events"], ["pending", "Waiting"], ["delivered", "Delivered"], ["failed", "Failed"], ["not_synced", "Not sent"]] as const;
const LABEL: Record<string, string> = { pending: "Waiting", delivered: "Delivered", failed: "Failed", not_synced: "Not sent" };
const COLOR: Record<string, string> = { pending: "var(--warn)", delivered: "var(--accent-ink)", failed: "var(--bad)", not_synced: "var(--muted)" };
const when = (t: string) => {
  const d = new Date(t);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
};

export default function OutboxPage() {
  const { mode, client, user, status } = useSession();
  const qc = useQueryClient();
  const [filter, setFilter] = useState<string>("All");
  const [msg, setMsg] = useState<{ text: string; bad: boolean } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [fill, setFill] = useState<{ id: string; fields: string[]; vals: Record<string, string> } | null>(null);
  const admin = mode === "api" && user?.role === "admin";

  const q = useQuery({ queryKey: ["outbox", filter], queryFn: () => client!.outbox(filter), enabled: admin && status === "ready", staleTime: 5_000 });
  const run = async (key: string, fn: () => Promise<{ ok: boolean; msg: string }>) => {
    setBusy(key);
    const r = await fn();
    setMsg({ text: r.msg, bad: !r.ok });
    setConfirm(null);
    if (r.ok) setFill(null);
    await qc.invalidateQueries({ queryKey: ["outbox"] });
    setBusy(null);
  };

  return (
    <>
      <PageHead eyebrow="Outbox" title="Messages to Maritera" intro="Every road milestone is queued here before it is sent to Maritera, so nothing is lost if Maritera is down. Admins can see what was sent and send again." />
      {mode === "demo" ? (
        <p className="box text-sm text-muted">The outbox lives on the Portline server, so there is nothing to show in demo mode. Connect the app to the API and sign in as an admin to see it.</p>
      ) : !admin ? (
        <p role="alert" className="box text-sm" style={{ borderColor: "var(--warn)" }}>The outbox is for admin accounts only. You are signed in as {user?.role ?? "no one"}.</p>
      ) : (
        <div className="flex min-w-0 flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by status">
              {FILTERS.map(([k, l]) => <button key={k} type="button" className="pill-btn" aria-pressed={filter === k} onClick={() => setFilter(k)}>{l}</button>)}
            </div>
            <button type="button" className="pill-solid" disabled={busy !== null} onClick={() => void run("dispatch", () => client!.dispatchOutbox())}>{busy === "dispatch" ? "Sending…" : "Send waiting events now"}</button>
          </div>
          {msg && <p role={msg.bad ? "alert" : "status"} className="rounded-xl border px-3 py-2 text-sm" style={{ borderColor: msg.bad ? "var(--bad)" : "var(--accent)", color: msg.bad ? "var(--bad)" : "var(--accent-ink)" }}>{msg.text}</p>}
          {q.isError ? (
            <LoadError message={q.error instanceof Error ? q.error.message : "Could not load the outbox."} onRetry={() => void q.refetch()} />
          ) : q.isPending ? (
            <p className="box text-sm text-muted" role="status">Loading outbox…</p>
          ) : q.data.length === 0 ? (
            <p className="box text-sm text-muted">No events match this filter.</p>
          ) : (
            <section className="box min-w-0 !p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[13px]">
                  <thead><tr>{["Event", "Job", "Type", "Status", "Tries", "Created", "Detail", ""].map((h) => <th key={h} className="whitespace-nowrap border-b border-line px-3 py-2.5 font-medium text-muted">{h}</th>)}</tr></thead>
                  <tbody>
                    {q.data.map((ev) => (
                      <tr key={ev.event_id} className="align-top">
                        <td className="border-b border-line px-3 py-2.5"><code className="text-[12px]">{ev.event_id.slice(0, 8)}</code></td>
                        <td className="border-b border-line px-3 py-2.5 font-semibold">{ev.job_ref}</td>
                        <td className="whitespace-nowrap border-b border-line px-3 py-2.5">{ev.event_type}</td>
                        <td className="border-b border-line px-3 py-2.5 font-semibold" style={{ color: COLOR[ev.status] ?? "var(--ink)" }}>{LABEL[ev.status] ?? ev.status}</td>
                        <td className="border-b border-line px-3 py-2.5">{ev.attempts}</td>
                        <td className="whitespace-nowrap border-b border-line px-3 py-2.5 text-muted">{when(ev.created_at)}</td>
                        <td className="max-w-[320px] break-words border-b border-line px-3 py-2.5 text-muted">{ev.last_error || JSON.stringify(ev.payload).slice(0, 90)}</td>
                        <td className="whitespace-nowrap border-b border-line px-3 py-2.5">
                          {ev.status === "not_synced" && missingFields(ev.event_type, ev.payload).length > 0 ? (
                            fill?.id === ev.event_id ? (
                              <form
                                className="flex min-w-[220px] flex-col gap-2"
                                aria-label={`Add missing details for ${ev.job_ref}`}
                                onSubmit={(e) => {
                                  e.preventDefault();
                                  const c = cleanSupply(fill.fields, fill.vals);
                                  if (!c.ok) return setMsg({ text: c.error, bad: true });
                                  void run(ev.event_id, () => client!.replayOutbox(ev.event_id, c.supply));
                                }}
                              >
                                <p className="text-muted">Enter the real values. They are added to this event and the original is kept in the audit log.</p>
                                {fill.fields.map((f) => (
                                  <label key={f} className="flex flex-col gap-1 text-[12px] text-muted">{fieldLabel(f)}
                                    <input className="rounded-lg border border-line bg-transparent px-2 py-1.5 text-[13px] text-ink" maxLength={255} value={fill.vals[f] ?? ""} onChange={(e) => setFill({ ...fill, vals: { ...fill.vals, [f]: e.target.value } })} />
                                  </label>
                                ))}
                                <span className="flex gap-2">
                                  <button type="submit" className="pill-solid" disabled={busy !== null}>{busy === ev.event_id ? "Sending…" : "Add and send"}</button>
                                  <button type="button" className="pill-btn" onClick={() => setFill(null)}>Cancel</button>
                                </span>
                              </form>
                            ) : (
                              <button type="button" className="pill-btn" onClick={() => setFill({ id: ev.event_id, fields: missingFields(ev.event_type, ev.payload), vals: {} })}>Add missing details</button>
                            )
                          ) : ev.status === "delivered" && confirm !== ev.event_id ? (
                            <button type="button" className="pill-btn" onClick={() => setConfirm(ev.event_id)}>Send again</button>
                          ) : ev.status === "delivered" ? (
                            <span className="flex items-center gap-2">
                              <span className="text-muted">Already delivered. Send again?</span>
                              <button type="button" className="pill-solid" disabled={busy !== null} onClick={() => void run(ev.event_id, () => client!.replayOutbox(ev.event_id))}>Yes, send</button>
                              <button type="button" className="pill-btn" onClick={() => setConfirm(null)}>No</button>
                            </span>
                          ) : (
                            <button type="button" className="pill-btn" disabled={busy !== null} onClick={() => void run(ev.event_id, () => client!.replayOutbox(ev.event_id))}>{busy === ev.event_id ? "Sending…" : "Send again"}</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          <p className="text-[13px] text-muted">Shows the newest 100 events. “Not sent” means Maritera has no published format for that event yet, so it is kept here only.</p>
        </div>
      )}
    </>
  );
}
