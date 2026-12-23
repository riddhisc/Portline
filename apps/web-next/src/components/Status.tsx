"use client";

import { useSession } from "@/lib/session";

export function LoadError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="box flex flex-wrap items-center justify-between gap-3 text-sm" style={{ borderColor: "var(--bad)" }}>
      <span style={{ color: "var(--bad)" }}>{message}</span>
      <button type="button" className="pill-btn" onClick={onRetry}>Try again</button>
    </div>
  );
}

/** Viewer and driver accounts can read everything but cannot change anything. */
export function ReadOnlyBanner() {
  const s = useSession();
  if (s.mode !== "api" || s.canWrite || !s.user) return null;
  return (
    <p role="status" className="mb-4 rounded-xl border border-line px-3 py-2 text-sm text-muted">
      You are signed in as <b className="text-ink">{s.user.role}</b>. You can look at everything here but not change it.
    </p>
  );
}

/** Disables every control inside it for read-only accounts. */
export function WriteZone({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  const { canWrite } = useSession();
  return <fieldset disabled={!canWrite} className={`m-0 min-w-0 border-0 p-0 ${className}`}>{children}</fieldset>;
}
