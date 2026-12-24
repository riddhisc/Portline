"use client";

import Link from "next/link";
import { TOUR_EVENT } from "@/lib/tour";

const ABOUT = [
  ["Fleet management", "Keep trucks, drivers, availability and assignments visible by region and readiness."],
  ["Dispatch and execution", "Plan the road leg, assign the right vehicle and follow every step to delivery."],
  ["Compliance and proof of delivery", "Keep lorry receipts, GSTIN, e-way bills and proof of delivery connected to the job."],
] as const;
const FLOW = [["Plan", "Create the job and prepare the road leg."], ["Assign", "Match the truck and driver to the work."], ["Execute", "Record each step and handle exceptions."], ["Deliver", "Confirm arrival with a proof of delivery."]] as const;
const TOGETHER = [
  ["Portline: the road leg", "Create a job, assign a truck and driver, and follow pickup and delivery. Drivers record steps and proof of delivery from their phone."],
  ["The handoff", "Road milestones are queued and sent to Maritera as signed messages. For imports, the design lets Maritera ask Portline for a pickup once the container is released."],
  ["Maritera: ocean and customs", "Documents, customs and vessel status, plus exceptions. Its status is meant to flow back so the whole journey shows in one place."],
] as const;

export default function HomePage() {
  return (
    <div className="flex flex-col gap-16">
      <section className="pt-6 sm:pt-12">
        <p className="flex items-center gap-3 text-[13px] font-semibold uppercase tracking-[0.18em] text-accentink"><span className="h-px w-6 bg-accent" />Portline</p>
        <h1 className="mt-3 max-w-3xl font-display text-[clamp(36px,6vw,64px)] font-extrabold leading-[1.05] tracking-tight">Road logistics and fleet execution, from dispatch to delivery.</h1>
        <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-muted">One workspace for trucks, drivers, jobs and proof of delivery.</p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href="/dashboard/" className="pill-solid">Open operations</Link>
          <button type="button" className="pill-btn" onClick={() => window.dispatchEvent(new Event(TOUR_EVENT))}>Take the guided tour</button>
          <Link href="/guide/" className="pill-btn">Read the Field Guide</Link>
        </div>
      </section>

      <section aria-labelledby="about-h">
        <p className="text-[13px] font-semibold uppercase tracking-[0.18em] text-accentink">About</p>
        <h2 id="about-h" className="mt-2 max-w-2xl font-display text-[clamp(26px,3.6vw,38px)] font-extrabold leading-tight">Every road leg in one clear workspace</h2>
        <p className="mt-3 max-w-2xl text-[17px] leading-relaxed text-muted">Portline gives operations teams one control surface for fleet, drivers, dispatch, compliance and delivery.</p>
        <div className="mt-6 grid gap-3 md:grid-cols-3">
          {ABOUT.map(([t, d]) => <div key={t} className="box"><h3 className="text-base font-bold">{t}</h3><p className="mt-2 text-sm leading-relaxed text-muted">{d}</p></div>)}
        </div>
      </section>

      <section aria-labelledby="how-h">
        <p className="text-[13px] font-semibold uppercase tracking-[0.18em] text-accentink">How it works</p>
        <h2 id="how-h" className="mt-2 font-display text-[clamp(26px,3.6vw,38px)] font-extrabold leading-tight">Plan to delivered</h2>
        <ol className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {FLOW.map(([t, d], n) => <li key={t} className="box"><span className="text-[13px] font-semibold text-accentink">Step {n + 1}</span><h3 className="mt-1 text-base font-bold">{t}</h3><p className="mt-1.5 text-sm text-muted">{d}</p></li>)}
        </ol>
      </section>

      <section aria-labelledby="two-h">
        <p className="text-[13px] font-semibold uppercase tracking-[0.18em] text-accentink">Road and ocean</p>
        <h2 id="two-h" className="mt-2 max-w-2xl font-display text-[clamp(26px,3.6vw,38px)] font-extrabold leading-tight">One journey, two connected systems</h2>
        <p className="mt-3 max-w-3xl text-[17px] leading-relaxed text-muted">Portline runs the road leg: the job, the truck, the driver and the delivery. Maritera runs the ocean and customs leg. They are built to talk through a signed API.</p>
        <div className="mt-6 grid gap-3 md:grid-cols-3">
          {TOGETHER.map(([t, d]) => <div key={t} className="box"><h3 className="text-base font-bold">{t}</h3><p className="mt-2 text-sm leading-relaxed text-muted">{d}</p></div>)}
        </div>
        <p className="mt-4 max-w-3xl text-[13.5px] text-muted">What is real and what is not: the API and the signed messages are built and tested here, but a live connection to a hosted Maritera has not been verified end to end. Customs, FASTag tolls and vessel positions are simulated. <Link href="/guide/#real-vs-simulated" className="underline hover:text-ink">Read the details</Link>.</p>
      </section>

      <section className="box flex flex-wrap items-center justify-between gap-4">
        <div><h2 className="font-display text-2xl font-extrabold">See it working</h2><p className="mt-1 text-muted">Open the dashboard, take the tour, or read how the two systems fit together.</p></div>
        <div className="flex flex-wrap gap-3"><Link href="/dashboard/" className="pill-solid">Open dashboard</Link><Link href="/guide/" className="pill-btn">Read the Field Guide</Link></div>
      </section>
    </div>
  );
}
