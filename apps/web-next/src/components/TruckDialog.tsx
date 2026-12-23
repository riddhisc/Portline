"use client";

import { WriteZone } from "./Status";
import { useState } from "react";
import { Field, Modal, Notice, fieldCls, sectionH } from "./Modal";
import { TruckStatusPill } from "./TruckStatus";
import { MAINT_STATUSES, MAINT_TYPES, MIN_REASON, fits, type MaintStatus } from "@/lib/fleet";
import type { useFleet } from "@/lib/useFleet";
import type { Shipment } from "@/lib/types";

type Fleet = ReturnType<typeof useFleet>;
const when = (t: string) => {
  const d = new Date(t);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
};

export function TruckDialog({ id, fleet, shipments, onClose }: { id: string; fleet: Fleet; shipments: Shipment[]; onClose: () => void }) {
  const t = fleet.trucks.find((x) => x.id === id);
  const [msg, setMsg] = useState<{ text: string; bad: boolean } | null>(null);
  const [pick, setPick] = useState("");
  const [why, setWhy] = useState("");
  const [needWhy, setNeedWhy] = useState(false);
  const [m, setM] = useState({ date: "", type: "Routine service", status: "Scheduled" as MaintStatus, cost: "", notes: "" });
  const [d, setD] = useState<{ name: string; phone: string; license: string } | null>(null);
  if (!t) return null;
  const driver = d ?? t.driver;
  const say = (r: { ok: boolean; msg: string }) => setMsg({ text: r.msg, bad: !r.ok });
  const open = shipments.filter((s) => s.status !== "Delivered" && !s.truckId);
  const current = t.assign ? shipments.find((s) => s.ref === t.assign!.ref) : undefined;
  const canPick = t.status === "Available" || !!t.assign;

  const doAssign = async (force: boolean) => {
    if (!pick) return setMsg({ text: "Choose a shipment first.", bad: true });
    const r = await fleet.assign(pick, t.id, force, needWhy ? why : undefined);
    if (r.code === "region") setNeedWhy(true);
    else {
      setNeedWhy(false);
      setWhy("");
      if (r.ok) setPick("");
    }
    say(r);
  };

  return (
    <Modal title={t.name} subtitle={`${t.cat} · ${t.cap}${t.make ? ` · ${t.make}` : ""} · ${t.region}`} onClose={onClose}>
      <WriteZone>
      <div className="mb-4 flex items-center gap-3">
        <TruckStatusPill status={t.status} />
        {t.job && <span className="text-sm text-muted">{t.job}</span>}
      </div>
      <Notice msg={msg} />

      <h3 className={sectionH}>Driver</h3>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field id="td-name" label="Name"><input id="td-name" className={fieldCls} maxLength={60} value={driver.name} onChange={(e) => setD({ ...driver, name: e.target.value })} /></Field>
        <Field id="td-phone" label="Phone"><input id="td-phone" type="tel" className={fieldCls} value={driver.phone} onChange={(e) => setD({ ...driver, phone: e.target.value })} /></Field>
        <Field id="td-lic" label="Licence number"><input id="td-lic" className={fieldCls} maxLength={30} value={driver.license} onChange={(e) => setD({ ...driver, license: e.target.value })} /></Field>
      </div>
      <button type="button" className="pill-btn mt-3" onClick={async () => { const r = await fleet.saveDriver(t.id, driver.name.trim(), driver.phone.trim(), driver.license.trim()); if (r.ok) setD(null); say(r); }}>Save driver</button>

      <h3 className={sectionH}>Assignment</h3>
      {t.assign ? (
        <p className="mb-3 text-sm"><b>{t.assign.ref}</b>{current && <span className="text-muted"> · {current.cust} · {current.origin} → {current.dest} · ETA {current.eta ?? "—"}</span>}</p>
      ) : t.status === "Maintenance" ? (
        <p className="text-sm text-muted">In maintenance, so it cannot be assigned.</p>
      ) : t.status === "In use" ? (
        <p className="text-sm text-muted">Marked in use for another job. Set it to Available to assign it.</p>
      ) : null}
      {canPick && (
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[220px] flex-1">
            <Field id="td-pick" label={t.assign ? "Reassign this truck to another shipment" : "Assign to a shipment (★ matches this truck's type and region)"}>
              <select id="td-pick" className={fieldCls} value={pick} onChange={(e) => { setPick(e.target.value); setNeedWhy(false); }}>
                <option value="">{open.length ? "Choose a shipment" : "No open shipments need a truck"}</option>
                {open.map((s) => (
                  <option key={s.ref} value={s.ref}>{!fits(s, t, "x".repeat(MIN_REASON)) && !fits(s, t) ? "★ " : ""}{s.ref} · {s.cust} · {s.origin} → {s.dest}</option>
                ))}
              </select>
            </Field>
          </div>
          <button type="button" className="pill-solid" onClick={() => doAssign(!!t.assign)}>{t.assign ? "Reassign" : "Assign"}</button>
          {t.assign && <button type="button" className="pill-btn" onClick={async () => say(await fleet.releaseTruckById(t.id))}>Release truck</button>}
        </div>
      )}
      {needWhy && (
        <div className="mt-3">
          <Field id="td-why" label={`Reason to use a truck from another region (at least ${MIN_REASON} characters)`}>
            <input id="td-why" className={fieldCls} value={why} onChange={(e) => setWhy(e.target.value)} />
          </Field>
          <button type="button" className="pill-btn mt-2" disabled={why.trim().length < MIN_REASON} onClick={() => doAssign(!!t.assign)}>Assign with this reason</button>
        </div>
      )}

      <h3 className={sectionH}>Maintenance</h3>
      {t.maint.length ? (
        <ul className="mb-3 divide-y divide-line text-sm">
          {t.maint.map((x) => (
            <li key={x.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span><span className="text-muted">{x.date}</span> · {x.type} · <b>{x.status}</b>{x.cost ? ` · ₹${x.cost}` : ""}{x.notes ? <span className="block text-muted">{x.notes}</span> : null}</span>
              <span className="flex gap-2">
                {x.status === "Scheduled" && <button type="button" className="pill-btn" onClick={async () => say(await fleet.setMaintenance(t.id, x.id, "In progress"))}>Start</button>}
                {x.status === "In progress" && <button type="button" className="pill-btn" onClick={async () => say(await fleet.setMaintenance(t.id, x.id, "Done"))}>Mark done</button>}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mb-3 text-sm text-muted">No maintenance records.</p>
      )}
      <div className="grid gap-3 sm:grid-cols-4">
        <Field id="tm-date" label="Date"><input id="tm-date" type="date" className={fieldCls} value={m.date} onChange={(e) => setM({ ...m, date: e.target.value })} /></Field>
        <Field id="tm-type" label="Type"><select id="tm-type" className={fieldCls} value={m.type} onChange={(e) => setM({ ...m, type: e.target.value })}>{MAINT_TYPES.map((x) => <option key={x}>{x}</option>)}</select></Field>
        <Field id="tm-status" label="Status"><select id="tm-status" className={fieldCls} value={m.status} onChange={(e) => setM({ ...m, status: e.target.value as MaintStatus })}>{MAINT_STATUSES.map((x) => <option key={x}>{x}</option>)}</select></Field>
        <Field id="tm-cost" label="Cost (₹, optional)"><input id="tm-cost" type="number" min={0} step="any" className={fieldCls} value={m.cost} onChange={(e) => setM({ ...m, cost: e.target.value })} /></Field>
      </div>
      <div className="mt-3"><Field id="tm-notes" label="Notes (optional)"><input id="tm-notes" maxLength={300} className={fieldCls} value={m.notes} onChange={(e) => setM({ ...m, notes: e.target.value })} /></Field></div>
      <button type="button" className="pill-btn mt-3" onClick={async () => { const r = await fleet.addMaintenance(t.id, m); if (r.ok) setM({ date: "", type: "Routine service", status: "Scheduled", cost: "", notes: "" }); say(r); }}>Add record</button>

      <h3 className={sectionH}>Vehicle history</h3>
      <ul className="divide-y divide-line text-sm">
        {t.log.slice(0, 30).map((x, i) => (
          <li key={`${x.t}-${i}`} className="flex gap-3 py-2"><span className="w-28 flex-none text-muted">{when(x.t)}</span>{x.e}</li>
        ))}
      </ul>
      </WriteZone>
    </Modal>
  );
}
