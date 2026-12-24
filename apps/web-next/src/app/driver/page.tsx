"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { PageHead } from "@/components/PageHead";
import { StatusPill } from "@/components/StatusPill";
import { LoadError, ReadOnlyBanner } from "@/components/Status";
import { Field, fieldCls } from "@/components/Modal";
import { STAGES, activeJobs, stageFor } from "@/lib/driver";
import { VoicePanel } from "@/components/VoicePanel";
import { useSession } from "@/lib/session";
import { useFleet } from "@/lib/useFleet";
import { useShipments } from "@/lib/useShipments";

type Loc = { lat: number; lng: number } | null;
const MAX_POD = 15 * 1024 * 1024;
const when = (t: string) => {
  const d = new Date(t);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
};

export default function DriverPage() {
  const s = useShipments();
  const fleet = useFleet();
  const { canDrive, user, mode } = useSession();
  const jobs = useMemo(() => activeJobs(s.rows), [s.rows]);
  const [ref, setRef] = useState("");
  const [msg, setMsg] = useState<{ text: string; bad: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [gps, setGps] = useState<{ on: boolean; text: string; loc: Loc }>({ on: false, text: "Location sharing is off.", loc: null });
  const watch = useRef<number | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const job = jobs.find((j) => j.ref === ref) ?? jobs[0];

  useEffect(() => () => {
    if (watch.current !== null) navigator.geolocation?.clearWatch(watch.current);
  }, []);

  const toggleGps = () => {
    if (gps.on) {
      if (watch.current !== null) navigator.geolocation.clearWatch(watch.current);
      watch.current = null;
      return setGps({ on: false, text: "Location sharing is off.", loc: null });
    }
    if (!navigator.geolocation) return setGps({ on: false, text: "This browser cannot share location.", loc: null });
    setGps({ on: true, text: "Looking for a GPS fix…", loc: null });
    watch.current = navigator.geolocation.watchPosition(
      (p) => {
        const loc = { lat: Number(p.coords.latitude.toFixed(5)), lng: Number(p.coords.longitude.toFixed(5)) };
        setGps({ on: true, text: `Location: ${loc.lat}, ${loc.lng}. Sent with your next step.`, loc });
      },
      (e) => {
        if (watch.current !== null) navigator.geolocation.clearWatch(watch.current);
        watch.current = null;
        setGps({ on: false, text: e.code === 1 ? "Location permission was refused, so nothing is shared." : "Could not get a location fix.", loc: null });
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 },
    );
  };

  const run = async (fn: () => Promise<{ ok: boolean; msg: string }>) => {
    setBusy(true);
    try {
      const r = await fn();
      setMsg({ text: r.msg, bad: !r.ok });
      return r.ok;
    } finally {
      setBusy(false);
    }
  };
  const stages = STAGES.filter((x) => !x.opsOnly || mode === "demo" || user?.role === "admin" || user?.role === "ops");
  const err = s.error || fleet.error;

  return (
    <>
      <PageHead eyebrow="Driver mode" title="On the road, one tap per step" intro="Record each step of a job, share your location with it, and upload proof of delivery. Large buttons, made for a phone." />
      {mode === "api" && !canDrive && <ReadOnlyBanner />}
      {err ? (
        <LoadError message={err} onRetry={() => { s.retry(); fleet.retry(); }} />
      ) : s.loading ? (
        <p className="box text-sm text-muted" role="status">Loading…</p>
      ) : !job ? (
        <p className="box text-sm text-muted">No active jobs. Create or assign a shipment first.</p>
      ) : (
        <fieldset disabled={!canDrive || busy} className="m-0 flex min-w-0 flex-col gap-3 border-0 p-0">
          <section className="box">
            <Field id="drv-job" label="Active job">
              <select id="drv-job" className={`${fieldCls} !text-base`} value={job.ref} onChange={(e) => { setRef(e.target.value); setMsg(null); }}>
                {jobs.map((j) => <option key={j.ref} value={j.ref}>{j.ref} · {j.cust} ({j.origin} → {j.dest})</option>)}
              </select>
            </Field>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button type="button" className="pill-btn" aria-pressed={gps.on} onClick={toggleGps}>{gps.on ? "Stop sharing location" : "Share my location"}</button>
              <span className="text-[13px] text-muted" role="status">{gps.text}</span>
            </div>
            <p className="mt-2 text-[13px] text-muted">Your location is only attached to the steps you record. It is not tracked in the background and no map is shown.</p>
          </section>

          {msg && <p role={msg.bad ? "alert" : "status"} className="rounded-xl border px-3 py-2 text-sm" style={{ borderColor: msg.bad ? "var(--bad)" : "var(--accent)", color: msg.bad ? "var(--bad)" : "var(--accent-ink)" }}>{msg.text}</p>}

          <section className="box min-w-0">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
              <div>
                <h2 className="font-display text-xl font-extrabold">{job.ref} · {job.cust}</h2>
                <p className="mt-1 text-sm text-muted">{job.origin} → {job.dest} via {job.port}</p>
              </div>
              <StatusPill status={job.status} />
            </div>
            <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
              {([["Cargo", job.cargo], ["Weight / packages", `${job.weight || "—"} kg / ${job.pkgs || "—"}`], ["Vehicle", job.truckName || "Unassigned"], ["ETA", job.eta || "—"]] as const).map(([k, v]) => (
                <div key={k}><dt className="text-[13px] text-muted">{k}</dt><dd className="font-semibold">{v}</dd></div>
              ))}
            </dl>
            <h3 className="mb-3 mt-6 text-xs font-bold uppercase tracking-widest text-muted">Record a step</h3>
            <div className="grid gap-2.5 [grid-template-columns:repeat(auto-fit,minmax(min(100%,170px),1fr))]">
              {stages.map((st, i) => (
                <button key={st.id} type="button" className="pill-solid min-h-14 justify-center !rounded-xl text-center" onClick={() => void run(() => fleet.milestone(job.ref, st, gps.loc))}>
                  {i + 1}. {st.label}
                </button>
              ))}
            </div>
            <VoicePanel
              jobs={jobs.map((j) => ({ ref: j.ref, job_ref: (j as { job_ref?: string }).job_ref, cust: j.cust, status: j.status }))}
              current={job.ref}
              allowed={(id) => stages.some((x) => x.id === id)}
              disabled={!canDrive || busy}
              onSelect={setRef}
              onExecute={async (e) => {
                const st = stageFor(e.stage);
                if (!st) return false;
                return run(() => fleet.milestone(e.ref, st, gps.loc, { via: "voice", transcript: e.transcript.slice(0, 200) }));
              }}
            />
            <h3 className="mb-3 mt-6 text-xs font-bold uppercase tracking-widest text-muted">Proof of delivery</h3>
            <div className="flex flex-wrap items-center gap-3">
              <input ref={file} id="drv-pod" type="file" accept="image/*,.pdf" capture="environment" aria-label="Choose a photo or PDF of the proof of delivery" className="min-w-0 max-w-full text-sm" />
              <button type="button" className="pill-btn" onClick={() => {
                const f = file.current?.files?.[0];
                if (!f) return setMsg({ text: "Choose a photo or PDF first.", bad: true });
                if (f.size > MAX_POD) return setMsg({ text: "That file is larger than 15 MB.", bad: true });
                void run(() => fleet.uploadPod(job.ref, f, gps.loc)).then((ok) => { if (ok && file.current) file.current.value = ""; });
              }}>Upload proof</button>
            </div>
            {mode === "api" && <p className="mt-2 text-[13px] text-muted">The server scans every file. A proof of delivery is only recorded once the scan is clean, so wait a moment and try again if it says so.</p>}
          </section>

          <section className="box min-w-0">
            <h2 className="text-base font-bold">Recent steps</h2>
            {job.history.length ? (
              <ul className="mt-3 divide-y divide-line text-sm">
                {job.history.slice(0, 8).map((h, i) => <li key={`${h.t}-${i}`} className="flex gap-3 py-2"><span className="w-28 flex-none text-muted">{when(h.t)}</span>{h.e}</li>)}
              </ul>
            ) : <p className="mt-2 text-sm text-muted">No steps recorded yet.</p>}
          </section>
        </fieldset>
      )}
    </>
  );
}
