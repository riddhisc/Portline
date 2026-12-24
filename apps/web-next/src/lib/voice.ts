/*
 * Voice command logic for Driver mode. Pure functions (no microphone, no DOM), so it is fully testable.
 * The browser's speech recogniser supplies the text; this file decides what it means. Nothing is ever
 * recorded without an explicit "confirm", every confirmation reads the job back, and unclear input is
 * refused, not guessed. English plus a few common Hinglish phrases (keyword matching, not a language model).
 *
 * Ported from the current site's voice-core.js. Stage ids are the new app's (see driver.ts).
 */
import type { StageId } from "./driver";

export const STAGE_LABELS: Record<StageId, string> = {
  arrived_pickup: "Reached pickup",
  loaded: "Cargo loaded",
  departed: "Departed pickup",
  arrived_consignee: "Arrived at destination",
  delivered: "Delivered",
  gate_in: "Reached port gate",
};

const STAGE_PHRASES: Array<[StageId, string[]]> = [
  ["gate_in", ["port gate", "reached port", "at port", "at the gate", "at gate", "gate in", "gate par", "gate pe", "port pahunch"]],
  ["arrived_pickup", ["reached pickup", "reach pickup", "reached the pickup", "reach the pickup", "arrived pickup", "arrived at pickup",
    "at pickup", "at the pickup", "pickup par", "pickup pe", "pickup pahunch", "reached loading"]],
  ["loaded", ["loaded", "loading done", "loading complete", "loading completed", "load complete", "load ho gaya", "bhar liya", "maal chadh"]],
  ["departed", ["departed", "left pickup", "left the pickup", "on the way", "on my way", "started trip", "start trip", "nikal gaya", "nikla", "chal pada", "rawana"]],
  ["arrived_consignee", ["reached destination", "arrived at destination", "arrived destination", "reached consignee", "arrived at consignee", "at destination", "destination par", "destination pe"]],
  ["delivered", ["delivered", "delivery done", "delivery complete", "delivery completed", "dropped off", "unloaded", "deliver ho gaya", "delivery ho gayi", "utaar diya"]],
];

const CONFIRM_WORDS = ["confirm", "confirmed", "yes", "yeah", "yep", "correct", "go ahead", "do it", "haan", "han", "ha", "theek hai", "thik hai", "kar do", "ok", "okay"];
const CANCEL_WORDS = ["cancel", "no", "nope", "stop", "wrong", "abort", "nahi", "nahin", "mat karo", "rehne do", "ruko"];
const STATUS_WORDS = ["status", "where is", "what next", "what is next", "kya status", "update me"];
const HELP_WORDS = ["help", "what can i say", "commands"];
const NEGATIONS = ["not", "never", "didn t", "did not", "haven t", "have not", "isn t", "is not", "nahi", "nahin", "not yet"];

const UNITS: Record<string, number> = { zero: 0, oh: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9,
  ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19 };
const TENS: Record<string, number> = { twenty: 20, thirty: 30, forty: 40, fourty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90 };
const ORDINALS: Record<string, number> = { first: 0, one: 0, "1": 0, second: 1, two: 1, "2": 1, third: 2, three: 2, "3": 2 };

const PENDING_MS = 30_000;
const DUPLICATE_MS = 60_000;

export interface VoiceJob {
  ref: string;
  job_ref?: string;
  cust?: string;
  status?: string;
}

export function normalize(text: string): string {
  let t = String(text || "").toLowerCase();
  t = t.replace(/[\u2019']/g, " ").replace(/[^a-z0-9\u0900-\u097f ]+/g, " ");
  t = t.replace(/\bpick up\b/g, "pickup").replace(/\bportgate\b/g, "port gate");
  return t.replace(/\s+/g, " ").trim();
}
const hasWord = (norm: string, phrase: string) => ` ${norm} `.includes(` ${phrase} `);
const hasAny = (norm: string, list: string[]) => list.some((p) => hasWord(norm, p));
const isNumToken = (t: string) => /^\d+$/.test(t) || t in UNITS || t in TENS || t === "double" || t === "triple";

/** "two zero double six eighty six" becomes one digit string per run of number words. */
export function numberSpans(norm: string): string[] {
  const toks = norm.split(" ");
  const spans: string[] = [];
  let i = 0;
  while (i < toks.length) {
    if (!isNumToken(toks[i]!)) { i++; continue; }
    let out = "";
    let count = 0;
    let onlyOh = true;
    while (i < toks.length && isNumToken(toks[i]!)) {
      const t = toks[i]!;
      if (/^\d+$/.test(t)) { out += t; onlyOh = false; count++; i++; continue; }
      if (t === "double" || t === "triple") {
        const rep = t === "double" ? 2 : 3;
        const nxt = toks[i + 1];
        if (nxt !== undefined && (/^\d$/.test(nxt) || (nxt in UNITS && UNITS[nxt]! < 10))) {
          const d = /^\d$/.test(nxt) ? nxt : String(UNITS[nxt]);
          out += d.repeat(rep);
          onlyOh = false; count++; i += 2; continue;
        }
        i++; continue;
      }
      if (t in TENS) {
        let v = TENS[t]!;
        const n2 = toks[i + 1];
        if (n2 !== undefined && n2 in UNITS && UNITS[n2]! >= 1 && UNITS[n2]! <= 9) { v += UNITS[n2]!; i += 2; } else i++;
        out += String(v); onlyOh = false; count++; continue;
      }
      if (t !== "oh") onlyOh = false;
      out += String(UNITS[t]); count++; i++;
    }
    if (out && !(count === 1 && onlyOh)) spans.push(out);
  }
  return spans;
}

/** Letters and digits spelled one by one ("e 7 9 2 c 6") for references such as JOB-E792C6. */
export function spelledCodes(norm: string): string[] {
  const toks = norm.split(" ");
  const codes: string[] = [];
  let cur = "";
  for (const t of toks) {
    if (/^[a-z]$/.test(t)) cur += t.toUpperCase();
    else if (/^\d$/.test(t)) cur += t;
    else if (t in UNITS && UNITS[t]! < 10) cur += String(UNITS[t]);
    else { if (cur.length >= 3) codes.push(cur); cur = ""; }
  }
  if (cur.length >= 3) codes.push(cur);
  return codes;
}

const jobLabel = (j: VoiceJob) => String(j.job_ref || j.ref || "");
const NAMES_JOB = /\b(job|ref|reference|shipment|order)\b/;

/** Candidates with a score. 70 or more means the speaker named the job. */
export function matchJobs(text: string, jobs: VoiceJob[]): Array<{ job: VoiceJob; score: number }> {
  const norm = normalize(text);
  const mentions = NAMES_JOB.test(norm);
  const spans = mentions ? numberSpans(norm) : [];
  const codes = mentions ? spelledCodes(norm) : [];
  const custTokens = norm.split(" ").filter((w) => w.length >= 4);
  const out: Array<{ job: VoiceJob; score: number }> = [];
  for (const j of jobs) {
    const jr = String(j.job_ref || "");
    const digits = jr.replace(/\D/g, "");
    const suffix = jr ? parseInt(jr.split("-").pop()!, 10) : NaN;
    const code = String(j.ref || "").toUpperCase().replace(/^JOB-/, "").replace(/[^A-Z0-9]/g, "");
    let best = 0;
    for (const sp of spans) {
      if (digits && sp === digits) best = Math.max(best, 100);
      else if (!Number.isNaN(suffix) && sp.length >= 1 && parseInt(sp, 10) === suffix) best = Math.max(best, 90);
      else if (digits && sp.length >= 3 && digits.slice(-sp.length) === sp) best = Math.max(best, 80);
    }
    for (const c of codes) {
      if (code && c === code) best = Math.max(best, 100);
      else if (code && c.length >= 3 && code.slice(-c.length) === c) best = Math.max(best, 70);
    }
    if (!best && j.cust) {
      const cn = ` ${normalize(j.cust)} `;
      for (const w of custTokens) {
        if (cn.includes(` ${w} `) && !(w in UNITS)) { best = 30; break; }
      }
    }
    if (best) out.push({ job: j, score: best });
  }
  return out.sort((a, b) => b.score - a.score);
}

const stagesHeard = (norm: string): StageId[] => STAGE_PHRASES.filter(([, ps]) => ps.some((p) => hasWord(norm, p))).map(([s]) => s);

export type Intent =
  | { type: "empty" } | { type: "multiple"; stages: StageId[] } | { type: "milestone"; stage: StageId; negated: boolean }
  | { type: "cancel" } | { type: "confirm" } | { type: "status" } | { type: "help" } | { type: "choice"; index: number } | { type: "unknown" };

export function parseIntent(text: string): Intent {
  const norm = normalize(text);
  if (!norm) return { type: "empty" };
  const stages = stagesHeard(norm);
  if (stages.length > 1) return { type: "multiple", stages };
  const negated = hasAny(norm, NEGATIONS);
  if (stages.length === 1) return { type: "milestone", stage: stages[0]!, negated };
  const confirm = hasAny(norm, CONFIRM_WORDS);
  const cancel = hasAny(norm, CANCEL_WORDS);
  if (cancel && !confirm) return { type: "cancel" };
  if (confirm && !cancel) return { type: "confirm" };
  if (hasAny(norm, STATUS_WORDS)) return { type: "status" };
  if (hasAny(norm, HELP_WORDS)) return { type: "help" };
  for (const w of norm.split(" ")) if (w in ORDINALS) return { type: "choice", index: ORDINALS[w]! };
  return { type: "unknown" };
}

const speakableRef = (label: string) => `job ending ${String(label).replace(/[^A-Za-z0-9]/g, "").slice(-4).split("").join(" ")}`;

export interface PendingInfo { ref: string; label: string; stage: StageId; stageLabel: string }
export interface VoiceReply {
  intent: string;
  say: string;
  speak: string;
  pending: PendingInfo | null;
  choices: Array<{ ref: string; label: string }> | null;
  /** set only after an explicit confirmation */
  execute: { ref: string; label: string; stage: StageId; stageLabel: string; transcript: string } | null;
}
export interface SessionOptions {
  jobs: () => VoiceJob[];
  current?: () => string;
  now?: () => number;
  /** stages this person may record; others are refused with an explanation */
  allowed?: (stage: StageId) => boolean;
}

export function createSession(o: SessionOptions) {
  const nowFn = o.now ?? Date.now;
  let pending: { ref: string; label: string; cust: string; stage: StageId; expires: number } | null = null;
  let choosing: { stage: StageId; options: VoiceJob[]; expires: number } | null = null;
  let lastDone: { ref: string; stage: StageId; at: number } | null = null;

  const describe = (p: typeof pending): PendingInfo | null => (p ? { ref: p.ref, label: p.label, stage: p.stage, stageLabel: STAGE_LABELS[p.stage] } : null);
  const reply = (intent: string, say: string, extra: Partial<VoiceReply> = {}): VoiceReply =>
    ({ intent, say, speak: say, pending: describe(pending), execute: null, choices: null, ...extra });
  const findByRef = (ref?: string) => o.jobs().find((j) => j.ref === ref) ?? null;

  function confirmPrompt(job: VoiceJob, stage: StageId): VoiceReply {
    const label = jobLabel(job);
    pending = { ref: job.ref, label, cust: job.cust || "", stage, expires: nowFn() + PENDING_MS };
    choosing = null;
    return {
      intent: "confirm_needed",
      say: `Mark "${STAGE_LABELS[stage]}" for ${label}${job.cust ? `, ${job.cust}` : ""}? Say confirm or cancel.`,
      speak: `Mark ${STAGE_LABELS[stage]} for ${speakableRef(label)}? Say confirm or cancel.`,
      pending: describe(pending), execute: null, choices: null,
    };
  }
  const expire = () => {
    const t = nowFn();
    if (pending && t > pending.expires) pending = null;
    if (choosing && t > choosing.expires) choosing = null;
  };

  function handle(text: string): VoiceReply {
    expire();
    const intent = parseIntent(text);
    const jobs = o.jobs();
    if (intent.type === "empty") return reply("empty", "I didn't catch that. Tap the microphone and try again.");
    if (intent.type === "multiple") return reply("multiple", `I heard more than one step. Please say one at a time, for example: ${STAGE_LABELS[intent.stages[0]!]}.`);

    if (intent.type === "milestone") {
      if (intent.negated) {
        pending = null;
        return reply("negated", 'I heard a "not". Nothing was recorded. Say the step without "not" when it has happened.');
      }
      if (o.allowed && !o.allowed(intent.stage)) {
        pending = null;
        return reply("not_allowed", `"${STAGE_LABELS[intent.stage]}" is recorded by operations, not by drivers. Nothing was recorded.`);
      }
      if (!jobs.length) return reply("no_jobs", "There are no active jobs to update.");
      const matches = matchJobs(text, jobs);
      const named = matches.filter((m) => m.score >= 70);
      const topScore = named.length ? named[0]!.score : 0;
      const top = named.filter((m) => m.score === topScore);
      if (top.length > 1) {
        choosing = { stage: intent.stage, options: top.slice(0, 3).map((m) => m.job), expires: nowFn() + PENDING_MS };
        pending = null;
        const listed = choosing.options.map((j, i) => `${i + 1}: ${jobLabel(j)}`).join("; ");
        return reply("choose_job", `Which job? ${listed}. Say first, second or third.`, { choices: choosing.options.map((j) => ({ ref: j.ref, label: jobLabel(j) })) });
      }
      if (top.length === 1) return confirmPrompt(top[0]!.job, intent.stage);
      const norm = normalize(text);
      if (NAMES_JOB.test(norm) && (numberSpans(norm).length || spelledCodes(norm).length)) {
        pending = null;
        return reply("unknown_job", "I could not find that job among your active jobs. Nothing was recorded.");
      }
      const weak = matches.filter((m) => m.score < 70);
      const current = findByRef(o.current?.());
      if (current) return confirmPrompt(current, intent.stage);
      if (jobs.length === 1) return confirmPrompt(jobs[0]!, intent.stage);
      if (weak.length === 1) return confirmPrompt(weak[0]!.job, intent.stage);
      return reply("which_job", "Which job? Say the job number, for example: job eighty six.");
    }

    if (intent.type === "choice" && choosing) {
      const picked = choosing.options[intent.index];
      if (!picked) return reply("choose_job", "Please say first, second or third.");
      return confirmPrompt(picked, choosing.stage);
    }

    if (intent.type === "confirm") {
      if (!pending) return reply("nothing_to_confirm", "There is nothing to confirm.");
      const p = pending;
      const t = nowFn();
      if (lastDone && lastDone.ref === p.ref && lastDone.stage === p.stage && t - lastDone.at < DUPLICATE_MS) {
        pending = null;
        return reply("duplicate", `${STAGE_LABELS[p.stage]} was already recorded for ${p.label} a moment ago. Nothing new was sent.`);
      }
      lastDone = { ref: p.ref, stage: p.stage, at: t };
      pending = null;
      return {
        intent: "execute", say: `Recording "${STAGE_LABELS[p.stage]}" for ${p.label}...`, speak: `Recording ${STAGE_LABELS[p.stage]}.`,
        pending: null, choices: null,
        execute: { ref: p.ref, label: p.label, stage: p.stage, stageLabel: STAGE_LABELS[p.stage], transcript: String(text || "") },
      };
    }

    if (intent.type === "cancel") {
      const had = !!(pending || choosing);
      pending = null; choosing = null;
      return reply("cancel", had ? "Cancelled. Nothing was recorded." : "Nothing to cancel.");
    }
    if (intent.type === "status") {
      const cur = findByRef(o.current?.()) || (jobs.length === 1 ? jobs[0]! : null);
      if (!cur) return reply("status", jobs.length ? `You have ${jobs.length} active jobs. Select one first.` : "There are no active jobs.");
      return reply("status", `${jobLabel(cur)} is ${cur.status || "active"}.`, { speak: `${speakableRef(jobLabel(cur))} is ${cur.status || "active"}.` });
    }
    if (intent.type === "help") return reply("help", "Say a step: reached pickup, cargo loaded, departed pickup, arrived at destination or delivered. I will ask you to confirm.");
    return reply("unknown", 'Sorry, I did not understand. Try: "departed pickup", "arrived at destination" or "delivered".');
  }

  return { handle, undoLast: () => { lastDone = null; }, state: () => ({ pending: describe(pending), choosing: !!choosing }) };
}
