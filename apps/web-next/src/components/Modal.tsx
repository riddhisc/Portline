"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** A native <dialog>: focus is trapped, Escape closes it, and focus returns to the opener. */
export function Modal({ title, subtitle, onClose, children }: { title: string; subtitle?: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    return () => d?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}
      className="m-auto w-[min(720px,calc(100vw-24px))] max-h-[90vh] overflow-y-auto rounded-2xl border border-line bg-card p-0 text-ink backdrop:bg-black/60"
    >
      <div className="flex items-start justify-between gap-4 border-b border-line p-5">
        <div>
          <h2 className="font-display text-xl font-extrabold">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}
        </div>
        <button type="button" className="pill-btn" onClick={onClose}>Close</button>
      </div>
      <div className="p-5">{children}</div>
    </dialog>
  );
}

export function Notice({ msg }: { msg: { text: string; bad: boolean } | null }) {
  if (!msg) return null;
  return (
    <p role={msg.bad ? "alert" : "status"} className="mb-4 rounded-xl border px-3 py-2 text-sm" style={{ borderColor: msg.bad ? "var(--bad)" : "var(--accent)", color: msg.bad ? "var(--bad)" : "var(--accent-ink)" }}>
      {msg.text}
    </p>
  );
}

export const fieldCls = "w-full rounded-xl border border-line bg-bg px-3 py-2 text-sm text-ink placeholder:text-muted";
export function Field({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-[13px] font-medium text-muted">{label}</label>
      {children}
    </div>
  );
}
export const sectionH = "mb-3 mt-6 text-xs font-bold uppercase tracking-widest text-muted";
