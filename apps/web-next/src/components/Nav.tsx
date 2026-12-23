"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import { useSession } from "@/lib/session";

const LINKS = [
  { href: "/dashboard/", label: "Dashboard" },
  { href: "/shipments/", label: "Shipments" },
  { href: "/fleet/", label: "Fleet" },
  { href: "/data/", label: "Data" },
];

export function Nav() {
  const path = usePathname() ?? "";
  const s = useSession();
  return (
    <header className="sticky top-0 z-30 border-b border-line backdrop-blur" style={{ background: "var(--navbg)" }}>
      <div className="mx-auto flex h-16 max-w-wrap items-center gap-6 px-[clamp(16px,2.4vw,32px)]">
        <Link href="/dashboard/" aria-label="Portline home">
          <Logo hideTextOnPhone />
        </Link>
        <nav aria-label="Main" className="flex min-w-0 gap-0.5 sm:gap-1">
          {LINKS.map((l) => {
            const on = path.startsWith(l.href.slice(0, -1));
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={on ? "page" : undefined}
                className={`rounded-full px-2.5 py-2 text-sm sm:px-4 sm:text-[15px] font-medium transition-colors ${on ? "bg-line text-ink" : "text-muted hover:text-ink"}`}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex flex-none items-center gap-3">
          {s.mode === "demo" ? (
            <span className="hidden rounded-full border border-accent/40 px-3 py-1 text-xs font-semibold text-accent sm:inline" style={{ background: "color-mix(in srgb, var(--accent) 10%, transparent)" }}>
              Demo mode
            </span>
          ) : s.user ? (
            <>
              <span className="hidden text-right text-xs leading-tight text-muted md:block">
                <span className="block max-w-[200px] truncate text-ink">{s.user.email}</span>
                {s.user.role}
              </span>
              <button type="button" onClick={s.signOut} aria-label="Sign out" title="Sign out" className="grid h-10 w-10 place-items-center rounded-full border border-line transition-colors hover:border-accent">
                <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 8l-4 4 4 4M6 12h11" /></svg>
              </button>
            </>
          ) : null}
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
