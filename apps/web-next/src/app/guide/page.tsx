"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHead } from "@/components/PageHead";
import { CHAPTERS, barWidth, chapterByKey, matchTerm, type Block } from "@/lib/guide";

const tone = (t: "real" | "sim") => (t === "real" ? "var(--accent)" : "var(--warn)");

function Flow({ labels, gapAfter }: { labels: string[]; gapAfter?: number }) {
  return (
    <ol className="my-2 flex flex-wrap items-center gap-y-3" aria-label={labels.join(" to ")}>
      {labels.map((l, i) => (
        <li key={l} className="flex items-center">
          <span className="rounded-xl border border-accent px-4 py-2.5 text-sm font-semibold">{l}</span>
          {i < labels.length - 1 && (
            gapAfter === i
              ? <span className="mx-2 text-[12px] font-bold" style={{ color: "var(--bad)" }}>— no visibility —</span>
              : <span className="mx-2 text-muted" aria-hidden="true">→</span>
          )}
        </li>
      ))}
    </ol>
  );
}

function Blocks({ blocks }: { blocks: Block[] }) {
  const [q, setQ] = useState("");
  return (
    <div className="flex flex-col gap-5">
      {blocks.map((b, i) => {
        switch (b.kind) {
          case "flow": return <Flow key={i} labels={b.labels} gapAfter={b.gapAfter} />;
          case "cards":
            return (
              <div key={i} className="grid gap-3 [grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr))]">
                {b.cards.map((c) => (
                  <div key={c.title} className="box !p-4">
                    {c.tag && <span className="mb-2 inline-block rounded-full border border-line px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-accentink">{c.tag}</span>}
                    <h3 className="text-[15px] font-bold">{c.title}</h3>
                    <p className="mt-1.5 text-sm leading-relaxed text-muted">{c.text}</p>
                  </div>
                ))}
              </div>
            );
          case "timeline":
            return (
              <ol key={i} className="flex flex-col gap-0 border-l border-line pl-5">
                {b.items.map((t) => (
                  <li key={t.time} className="relative pb-5 last:pb-0">
                    <i className="absolute -left-[26px] top-1.5 h-2.5 w-2.5 rounded-full bg-accent" aria-hidden="true" />
                    <span className="text-[13px] font-semibold text-accentink">{t.time}</span>
                    <h3 className="text-[15px] font-bold">{t.title}</h3>
                    <p className="mt-0.5 text-sm text-muted">{t.text}</p>
                  </li>
                ))}
              </ol>
            );
          case "note": return <p key={i} className="text-[13.5px] text-muted">{b.text}</p>;
          case "two":
            return (
              <div key={i} className="grid gap-3 md:grid-cols-2">
                {[b.left, b.right].map((c) => {
                  const List = "ordered" in c && c.ordered ? "ol" : "ul";
                  return (
                    <section key={c.title} className="box min-w-0" style={{ borderTopColor: tone(c.tone), borderTopWidth: 3 }}>
                      <h3 className="text-base font-bold">{c.title}</h3>
                      <List className={`mt-2 space-y-1.5 pl-5 text-sm text-muted ${List === "ol" ? "list-decimal" : "list-disc"}`}>{c.items.map((x) => <li key={x}>{x}</li>)}</List>
                    </section>
                  );
                })}
              </div>
            );
          case "glossary": {
            const shown = b.terms.filter((t) => matchTerm(t, q));
            return (
              <div key={i}>
                <label htmlFor="gd-q" className="sr-only">Search the glossary</label>
                <input id="gd-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search a term, for example demurrage" className="mb-3 w-full max-w-md rounded-xl border border-line bg-bg px-3 py-2 text-sm text-ink placeholder:text-muted" />
                <div className="grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(min(100%,250px),1fr))]">
                  {shown.map((t) => (
                    <div key={t.short} className="box !p-4"><h3 className="text-[15px] font-bold">{t.short}</h3><span className="text-[12px] font-semibold text-accentink">{t.long}</span><p className="mt-1.5 text-sm text-muted">{t.text}</p></div>
                  ))}
                </div>
                {shown.length === 0 && <p className="text-sm text-muted" role="status">No term matches “{q}”.</p>}
              </div>
            );
          }
          case "corridors": {
            const max = Math.max(...b.rows.map((r) => r.km));
            return (
              <ul key={i} className="flex flex-col gap-3">
                {b.rows.map((r) => (
                  <li key={r.name} className="grid items-center gap-x-4 gap-y-1 sm:grid-cols-[minmax(0,260px)_1fr_150px]">
                    <span className="text-sm font-semibold">{r.name}</span>
                    <span className="h-2.5 rounded-full bg-line" aria-hidden="true"><i className="block h-full rounded-full bg-accent" style={{ width: `${barWidth(r.km, max)}%` }} /></span>
                    <span className="text-[13px] text-muted">{r.km.toLocaleString("en")} km · {r.time}</span>
                  </li>
                ))}
              </ul>
            );
          }
          case "steps":
            return (
              <div key={i} className="grid gap-3 [grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr))]">
                {b.steps.map((s, n) => (
                  <div key={s.title} className="box !p-4">
                    <span className="grid h-7 w-7 place-items-center rounded-full border border-accent text-[13px] font-bold text-accentink">{n + 1}</span>
                    <h3 className="mt-2 text-[15px] font-bold">{s.title}</h3>
                    <p className="mt-1 text-sm text-muted">{s.text}</p>
                    <Link href={s.href} className="mt-3 inline-block text-sm font-semibold text-accentink hover:underline">{s.go} →</Link>
                  </div>
                ))}
              </div>
            );
        }
      })}
    </div>
  );
}

export default function GuidePage() {
  const [key, setKey] = useState(CHAPTERS[0]!.key);
  useEffect(() => {
    const h = window.location.hash.slice(1);
    if (chapterByKey(h)) setKey(h);
  }, []);
  const pick = (k: string) => {
    setKey(k);
    history.replaceState(null, "", `#${k}`);
  };
  const ch = chapterByKey(key)!;
  return (
    <>
      <PageHead eyebrow="Field Guide" title="How Portline works" intro="The idea, the architecture, what is real and what is simulated, and the words you will meet on the road." />
      <div className="mb-6 flex flex-wrap gap-2" role="group" aria-label="Chapters">
        {CHAPTERS.map((c) => <button key={c.key} type="button" className="pill-btn" aria-pressed={c.key === key} onClick={() => pick(c.key)}>{c.title}</button>)}
      </div>
      <p className="mb-5 max-w-3xl text-[17px] leading-relaxed">{ch.lead}</p>
      <Blocks key={ch.key} blocks={ch.blocks} />
    </>
  );
}
