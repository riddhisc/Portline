"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import { useSession } from "@/lib/session";
import { TOUR_EVENT } from "@/lib/tour";

const LINKS = [
  { href: "/dashboard/", label: "Dashboard" },
  { href: "/shipments/", label: "Shipments" },
  { href: "/fleet/", label: "Fleet" },
  { href: "/driver/", label: "Driver" },
  { href: "/outbox/", label: "Outbox" },
  { href: "/impact/", label: "Impact" },
  { href: "/data/", label: "Data" },
  { href: "/guide/", label: "Guide" },
];

export function Nav() {
  const path = usePathname() ?? "";
  const s = useSession();
  const [open, setOpen] = useState(false);
  // the outbox is an admin screen, so other accounts (and demo mode) do not get the link
  const links = LINKS.filter((l) => l.href !== "/outbox/" || (s.mode === "api" && s.user?.role === "admin"));
  useEffect(() => setOpen(false), [path]);
  return (
    <header className="sticky top-0 z-30 border-b border-line backdrop-blur" style={{ background: "var(--navbg)" }}>
      <div className="mx-auto flex h-16 max-w-wrap items-center gap-6 px-[clamp(16px,2.4vw,32px)]">
        <Link href="/" aria-label="Portline home">
          <Logo hideTextOnPhone />
        </Link>
        <nav aria-label="Main" className="hidden min-w-0 gap-1 lg:flex">
          {links.map((l) => {
            const on = path.startsWith(l.href.slice(0, -1));
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={on ? "page" : undefined}
                className={`rounded-full px-3 xl:px-4 py-2 text-[15px] font-medium transition-colors ${on ? "bg-line text-ink" : "text-muted hover:text-ink"}`}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex flex-none items-center gap-3">
          {s.mode === "demo" ? (
            <span className="hidden rounded-full border border-accent/40 px-3 py-1 text-xs font-semibold text-accentink sm:inline" style={{ background: "color-mix(in srgb, var(--accent) 10%, transparent)" }}>
              Demo mode
            </span>
          ) : s.user ? (
            <>
              <span className="hidden text-right text-xs leading-tight text-muted xl:block">
                <span className="block max-w-[200px] truncate text-ink">{s.user.email}</span>
                {s.user.role}
              </span>
              <button type="button" onClick={s.signOut} aria-label="Sign out" title="Sign out" className="grid h-10 w-10 place-items-center rounded-full border border-line transition-colors hover:border-accent">
                <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 8l-4 4 4 4M6 12h11" /></svg>
              </button>
            </>
          ) : null}
          <button type="button" onClick={() => window.dispatchEvent(new Event(TOUR_EVENT))} aria-label="Guided tour" title="Guided tour" className="grid h-10 w-10 place-items-center rounded-full border border-line transition-colors hover:border-accent">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M9.6 9.4a2.5 2.5 0 1 1 4.6 1.3c-.8 1.1-2.2 1.4-2.2 3M12 17.2h.01" /></svg>
          </button>
          <ThemeToggle />
          <button type="button" className="grid h-10 w-10 place-items-center rounded-full border border-line lg:hidden" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls="mobile-nav" onClick={() => setOpen(!open)}>
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">{open ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}</svg>
          </button>
        </div>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label="Main (menu)" className="border-t border-line px-[clamp(16px,2.4vw,32px)] py-2 lg:hidden">
          <ul>
            {links.map((l) => (
              <li key={l.href}>
                <Link href={l.href} aria-current={path.startsWith(l.href.slice(0, -1)) ? "page" : undefined} className="block border-b border-line py-3 text-[16px] font-medium last:border-0 aria-[current=page]:text-accentink">{l.label}</Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </header>
  );
}
