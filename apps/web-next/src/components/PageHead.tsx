import type { ReactNode } from "react";

export function PageHead({ eyebrow, title, intro, children }: { eyebrow: string; title: string; intro?: string; children?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <p className="flex items-center gap-3 text-[13px] font-semibold uppercase tracking-[0.18em] text-accentink">
          <span className="h-px w-6 bg-accent" />
          {eyebrow}
        </p>
        <h1 className="mt-2 font-display text-[clamp(30px,4vw,46px)] font-extrabold leading-tight tracking-tight">{title}</h1>
        {intro && <p className="mt-3 max-w-2xl text-[17px] leading-relaxed text-muted">{intro}</p>}
      </div>
      {children}
    </div>
  );
}
