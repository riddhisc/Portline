"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { createSession, type PendingInfo, type VoiceJob, type VoiceReply } from "@/lib/voice";
import type { StageId } from "@/lib/driver";

interface Recognition {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}
type RecognitionCtor = new () => Recognition;
const recognitionCtor = (): RecognitionCtor | null => {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
};

const ERRORS: Record<string, string> = {
  "not-allowed": "Microphone permission was refused. You can type the command instead.",
  "service-not-allowed": "Speech recognition is not allowed on this browser. You can type the command instead.",
  "no-speech": "I did not hear anything. Tap the microphone and try again.",
  "audio-capture": "No microphone was found. You can type the command instead.",
  network: "Speech recognition needs a connection and could not reach its service. You can type the command instead.",
};

interface Props {
  jobs: VoiceJob[];
  current: string;
  allowed: (stage: StageId) => boolean;
  disabled: boolean;
  onSelect: (ref: string) => void;
  /** Records the step. Resolves true when it was recorded. */
  onExecute: (e: NonNullable<VoiceReply["execute"]>) => Promise<boolean>;
}

export function VoicePanel({ jobs, current, allowed, disabled, onSelect, onExecute }: Props) {
  const live = useRef({ jobs, current, allowed });
  live.current = { jobs, current, allowed };
  const session = useMemo(
    () => createSession({ jobs: () => live.current.jobs, current: () => live.current.current, allowed: (s) => live.current.allowed(s) }),
    [],
  );
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [heard, setHeard] = useState("");
  const [say, setSay] = useState("");
  const [pending, setPending] = useState<PendingInfo | null>(null);
  const [choices, setChoices] = useState<VoiceReply["choices"]>(null);
  const [speak, setSpeak] = useState(false);
  const [typed, setTyped] = useState("");
  const rec = useRef<Recognition | null>(null);
  const lastCommand = useRef("");

  useEffect(() => {
    setSupported(!!recognitionCtor());
    try { setSpeak(localStorage.getItem("pl-voice-speak") === "1"); } catch { /* storage may be unavailable */ }
    return () => { rec.current?.stop(); window.speechSynthesis?.cancel(); };
  }, []);

  const talk = (text: string) => {
    if (!speak || !window.speechSynthesis) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-IN";
    window.speechSynthesis.speak(u);
  };

  const apply = async (text: string) => {
    setHeard(text);
    const r = session.handle(text);
    setSay(r.say); setPending(r.pending); setChoices(r.choices);
    talk(r.speak);
    if (r.pending) { onSelect(r.pending.ref); if (r.intent === "confirm_needed") lastCommand.current = text; }
    if (r.execute) {
      const ok = await onExecute({ ...r.execute, transcript: lastCommand.current || r.execute.transcript });
      if (!ok) {
        session.undoLast();
        const t = "That did not go through, so nothing was recorded. The message above says why. You can try again.";
        setSay(t); talk(t);
      } else {
        const t = `Recorded: ${r.execute.stageLabel} for ${r.execute.label}.`;
        setSay(t); talk(t);
      }
    }
  };

  const listen = () => {
    const Ctor = recognitionCtor();
    if (!Ctor) return;
    if (listening) { rec.current?.stop(); return; }
    window.speechSynthesis?.cancel();
    const r = new Ctor();
    r.lang = "en-IN"; r.interimResults = false; r.maxAlternatives = 1;
    r.onresult = (e) => { const t = e.results[0]?.[0]?.transcript ?? ""; void apply(t); };
    r.onerror = (e) => { setSay(ERRORS[e.error] ?? "Speech recognition failed. You can type the command instead."); setListening(false); };
    r.onend = () => setListening(false);
    rec.current = r;
    setSay("Listening…");
    setListening(true);
    try { r.start(); } catch { setListening(false); setSay("Could not start the microphone. You can type the command instead."); }
  };

  const toggleSpeak = (on: boolean) => {
    setSpeak(on);
    try { localStorage.setItem("pl-voice-speak", on ? "1" : "0"); } catch { /* ignore */ }
    if (!on) window.speechSynthesis?.cancel();
  };

  return (
    <section aria-labelledby="voice-h" className="mt-6 rounded-xl border border-line p-3">
      <h3 id="voice-h" className="text-xs font-bold uppercase tracking-widest text-muted">Voice commands</h3>
      <p className="mt-1 text-[13px] text-muted">
        Say one step, for example &ldquo;departed pickup&rdquo; or &ldquo;job eighty six delivered&rdquo;. Nothing is recorded until you confirm.
        {supported ? " Your browser may send the audio to its own speech service to turn it into text." : " This browser has no speech recognition, so type the command below."}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        {supported && (
          <button type="button" className="pill-solid min-h-12" disabled={disabled} aria-pressed={listening} onClick={listen}>
            {listening ? "Stop listening" : "Tap and speak"}
          </button>
        )}
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={speak} onChange={(e) => toggleSpeak(e.target.checked)} /> Read replies aloud
        </label>
      </div>
      <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); const t = typed.trim(); if (t) { setTyped(""); void apply(t); } }}>
        <input id="voice-typed" aria-label="Type a voice command" className="min-w-0 flex-1 rounded-xl border border-line bg-transparent px-3 py-2 text-base" placeholder="e.g. departed pickup" value={typed} onChange={(e) => setTyped(e.target.value)} maxLength={200} />
        <button type="submit" className="pill-btn" disabled={disabled}>Send</button>
      </form>
      <div aria-live="polite" className="mt-3 text-sm">
        {heard && <p className="text-muted">Heard: &ldquo;{heard}&rdquo;</p>}
        {say && <p className="mt-1 font-semibold" id="voice-say">{say}</p>}
      </div>
      {pending && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="pill-solid min-h-12" disabled={disabled} onClick={() => void apply("confirm")}>Confirm</button>
          <button type="button" className="pill-btn min-h-12" onClick={() => void apply("cancel")}>Cancel</button>
        </div>
      )}
      {choices && (
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Which job?">
          {choices.map((c, i) => <button key={c.ref} type="button" className="pill-btn" onClick={() => void apply(["first", "second", "third"][i] ?? "first")}>{i + 1}. {c.label}</button>)}
        </div>
      )}
    </section>
  );
}
