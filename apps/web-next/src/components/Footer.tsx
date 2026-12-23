"use client";

import Link from "next/link";
import { Logo } from "./Logo";
import { useSession } from "@/lib/session";

export function Footer() {
  const { mode } = useSession();
  return (
    <footer className="mt-20 border-t border-line">
      <div className="mx-auto flex max-w-wrap flex-wrap items-start justify-between gap-8 px-[clamp(16px,2.4vw,32px)] py-10">
        <div className="max-w-md">
          <Logo />
          <p className="mt-3 text-sm leading-relaxed text-muted">
            Road logistics and fleet execution, from dispatch to delivery. Trucks, drivers, jobs and proof of delivery in one workspace.
          </p>
        </div>
        <div>
          <h2 className="text-xs font-bold uppercase tracking-widest">Workspace</h2>
          <ul className="mt-3 space-y-2 text-sm text-muted">
            <li><Link className="hover:text-ink" href="/">Home</Link></li>
            <li><Link className="hover:text-ink" href="/dashboard/">Dashboard</Link></li>
            <li><Link className="hover:text-ink" href="/shipments/">Shipments</Link></li>
            <li><Link className="hover:text-ink" href="/fleet/">Fleet</Link></li>
            <li><Link className="hover:text-ink" href="/driver/">Driver mode</Link></li>
            <li><Link className="hover:text-ink" href="/outbox/">Outbox</Link></li>
            <li><Link className="hover:text-ink" href="/impact/">Impact</Link></li>
            <li><Link className="hover:text-ink" href="/data/">Data centre</Link></li>
            <li><Link className="hover:text-ink" href="/guide/">Field Guide</Link></li>
          </ul>
        </div>
      </div>
      <p className="mx-auto max-w-wrap px-[clamp(16px,2.4vw,32px)] pb-8 text-center text-[13px] text-muted">
        © 2026 Portline · Road Logistics &amp; Fleet Execution · {mode === "demo" ? "Demo mode: sample data saved in this browser only. No server is used." : "Connected to the Portline server."}
      </p>
    </footer>
  );
}
