"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { TOUR, TOUR_EVENT } from "@/lib/tour";
import { Modal } from "./Modal";

/** A step-by-step walkthrough of the app. Opened from the header or from the Home page. */
export function Tour() {
  const [open, setOpen] = useState(false);
  const [i, setI] = useState(0);
  useEffect(() => {
    const on = () => { setI(0); setOpen(true); };
    window.addEventListener(TOUR_EVENT, on);
    return () => window.removeEventListener(TOUR_EVENT, on);
  }, []);
  if (!open) return null;
  const s = TOUR[i]!;
  const last = i === TOUR.length - 1;
  return (
    <Modal title="Guided tour" subtitle={`Step ${i + 1} of ${TOUR.length}`} onClose={() => setOpen(false)}>
      <div aria-live="polite">
        <h3 className="font-display text-xl font-extrabold">{s.title}</h3>
        <p className="mt-2 text-[15px] leading-relaxed text-muted">{s.text}</p>
        <Link href={s.href} onClick={() => setOpen(false)} className="mt-3 inline-block text-sm font-semibold text-accentink hover:underline">Go to {s.title.replace(" (admin only)", "")} →</Link>
      </div>
      <ol className="mt-5 flex gap-1.5" aria-label="Progress">
        {TOUR.map((t, n) => <li key={t.title} aria-current={n === i ? "step" : undefined} className="h-1.5 flex-1 rounded-full" style={{ background: n <= i ? "var(--accent)" : "var(--line)" }} />)}
      </ol>
      <div className="mt-5 flex justify-between gap-2">
        <button type="button" className="pill-btn" disabled={i === 0} onClick={() => setI(i - 1)}>Back</button>
        {last ? <button type="button" className="pill-solid" onClick={() => setOpen(false)}>Finish</button> : <button type="button" className="pill-solid" onClick={() => setI(i + 1)}>Next</button>}
      </div>
    </Modal>
  );
}
