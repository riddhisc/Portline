"use client";

import { WriteZone } from "./Status";
import { useState } from "react";
import { Field, Modal, Notice, fieldCls, sectionH } from "./Modal";
import { StatusPill } from "./StatusPill";
import { MIN_REASON, PROGRESS, fits } from "@/lib/fleet";
import { fmtDate } from "@/lib/domain";
import { STATUSES, type Shipment, type Status } from "@/lib/types";
import type { useFleet } from "@/lib/useFleet";

type Fleet = ReturnType<typeof useFleet>;
const when = (t: string) => {
  const d = new Date(t);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
};

export function ShipmentDialog({ refId, shipments, fleet, onClose }: { refId: string; shipments: Shipment[]; fleet: Fleet; onClose: () => void }) {
  const o = shipments.find((s) => s.ref === refId);
  const [msg, setMsg] = useState<{ text: string; bad: boolean } | null>(null);
  const [status, setStatus] = useState<Status | "">("");
  const [note, setNote] = useState("");
  const [pick, setPick] = useState("");
  const [why, setWhy] = useState("");
  const [needWhy, setNeedWhy] = useState(false);
  const [txt, setTxt] = useState("");
  if (!o) return null;
  const say = (r: { ok: boolean; msg: string }) => setMsg({ text: r.msg, bad: !r.ok });
  const truck = o.truckId ? fleet.trucks.find((t) => t.id === o.truckId) : undefined;
  const idx = PROGRESS.indexOf((o.status === "Held" ? (o.heldFrom as Status | null | undefined) ?? "Customs" : o.status) as Status);
  const free = fleet.trucks
    .filter((t) => t.status === "Available" && !t.assign && t.id !== o.truckId)
    .sort((a, b) => Number(b.cat === o.truckType && b.region === o.region) - Number(a.cat === o.truckType && a.region === o.region));
  const doAssign = async () => {
    if (!pick) return setMsg({ text: "Choose a vehicle first.", bad: true });
    const r = await fleet.assign(o.ref, pick, false, needWhy ? why : undefined);
    if (r.code === "region") setNeedWhy(true);
    else {
      setNeedWhy(false);
      setWhy("");
      if (r.ok) setPick("");
    }
    say(r);
  };
  const info: Array<[string, string]> = [
    ["Customer", o.cust], ["Route", `${o.origin} → ${o.dest}`], ["Port", o.port], ["Region", o.region ?? "Unassigned"],
    ["Cargo", o.cargo], ["HS code", o.hs || "—"], ["Vehicle type", o.truckType], ["ETA", fmtDate(o.eta)],
    ["Actual delivery", o.actual ? fmtDate(o.actual) : "—"], ["Weight (kg)", String(o.weight || "—")], ["Packages", String(o.pkgs || "—")],
  ];

  return (
    <Modal title={o.ref} subtitle={`${o.type} · ${o.cust}`} onClose={onClose}>
      <WriteZone>
      <Notice msg={msg} />
      <ol className="mb-2 flex flex-wrap gap-x-5 gap-y-2 text-[13px]" aria-label="Progress">
        {PROGRESS.map((s, i) => (
          <li key={s} className="flex items-center gap-1.5" style={{ color: i < idx ? "var(--accent-ink)" : i === idx ? (o.status === "Held" ? "var(--bad)" : "var(--ink)") : "var(--muted)", fontWeight: i === idx ? 700 : 500 }}>
            <i className="h-2 w-2 rounded-full" style={{ background: i <= idx ? "currentColor" : "var(--line)" }} />{s}
          </li>
        ))}
      </ol>
      {o.status === "Held" && <p className="mb-2 text-sm" style={{ color: "var(--bad)" }}>On hold at {o.heldFrom ?? "Customs"}.</p>}

      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div className="min-w-[150px] flex-1">
          <Field id="sd-status" label="Update status">
            <select id="sd-status" className={fieldCls} value={status || o.status} onChange={(e) => setStatus(e.target.value as Status)}>
              {STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
        </div>
        <div className="min-w-[180px] flex-[2]"><Field id="sd-note" label="Note (optional)"><input id="sd-note" maxLength={200} className={fieldCls} value={note} onChange={(e) => setNote(e.target.value)} /></Field></div>
        <button type="button" className="pill-solid" onClick={async () => { const r = await fleet.setStatus(o.ref, (status || o.status) as Status, note.trim()); if (r.ok) { setNote(""); setStatus(""); } say(r); }}>Update</button>
      </div>

      <h3 className={sectionH}>Vehicle</h3>
      {truck && (
        <p className="mb-3 text-sm"><b>{truck.name}</b> · {truck.cat} · {truck.region}<br /><span className="text-muted">Driver: {truck.driver.name || "not set"}{truck.driver.phone ? ` · ${truck.driver.phone}` : ""}</span></p>
      )}
      {o.status === "Delivered" ? (
        <p className="text-sm text-muted">{truck ? "" : "Delivered. No vehicle is assigned."}</p>
      ) : fleet.loading ? (
        <p className="text-sm text-muted">Loading fleet…</p>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[220px] flex-[2]">
              <Field id="sd-veh" label={truck ? "Change vehicle" : "Assign a vehicle"}>
                <select id="sd-veh" className={fieldCls} value={pick} onChange={(e) => { setPick(e.target.value); setNeedWhy(false); }}>
                  <option value="">{free.length ? "Choose a vehicle" : "No free vehicles"}</option>
                  {free.map((t) => (
                    <option key={t.id} value={t.id}>{!fits(o, t, "x".repeat(MIN_REASON)) && !fits(o, t) ? "★ " : ""}{t.name} · {t.cat} · {t.region}</option>
                  ))}
                </select>
              </Field>
            </div>
            <button type="button" className="pill-solid" onClick={doAssign}>{truck ? "Change" : "Assign"}</button>
            {truck && <button type="button" className="pill-btn" onClick={async () => say(await fleet.releaseFromShipment(o.ref, "released from shipment panel"))}>Release</button>}
          </div>
          <p className="mt-2 text-xs text-muted">★ matches the shipment&apos;s vehicle type and region.</p>
          {needWhy && (
            <div className="mt-3">
              <Field id="sd-why" label={`Reason to use a truck from another region (at least ${MIN_REASON} characters)`}>
                <input id="sd-why" className={fieldCls} value={why} onChange={(e) => setWhy(e.target.value)} />
              </Field>
              <button type="button" className="pill-btn mt-2" disabled={why.trim().length < MIN_REASON} onClick={doAssign}>Assign with this reason</button>
            </div>
          )}
        </>
      )}

      <h3 className={sectionH}>Details</h3>
      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        {info.map(([k, v]) => (<div key={k}><dt className="text-[13px] text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>))}
        <div><dt className="text-[13px] text-muted">Status</dt><dd className="mt-0.5"><StatusPill status={o.status} /></dd></div>
      </dl>
      {o.flags.length > 0 && <p className="mt-3 text-sm" style={{ color: "var(--warn)" }}>Needs review: {o.flags.join(", ")}.</p>}

      <h3 className={sectionH}>Internal notes</h3>
      <Field id="sd-txt" label="Add a note (visible to your team only)"><textarea id="sd-txt" maxLength={500} rows={2} className={fieldCls} value={txt} onChange={(e) => setTxt(e.target.value)} /></Field>
      <button type="button" className="pill-btn mt-2" onClick={async () => { const r = await fleet.addNote(o.ref, txt); if (r.ok) setTxt(""); say(r); }}>Add note</button>
      {o.notes.length > 0 ? (
        <ul className="mt-3 divide-y divide-line text-sm">
          {(o.notes as Array<{ t: string; txt: string }>).map((n, i) => (<li key={`${n.t}-${i}`} className="flex gap-3 py-2"><span className="w-28 flex-none text-muted">{when(n.t)}</span>{n.txt}</li>))}
        </ul>
      ) : <p className="mt-3 text-sm text-muted">No notes yet.</p>}

      <h3 className={sectionH}>History</h3>
      <ul className="divide-y divide-line text-sm">
        {o.history.slice(0, 40).map((n, i) => (<li key={`${n.t}-${i}`} className="flex gap-3 py-2"><span className="w-28 flex-none text-muted">{when(n.t)}</span>{n.e}</li>))}
      </ul>
      </WriteZone>
    </Modal>
  );
}
