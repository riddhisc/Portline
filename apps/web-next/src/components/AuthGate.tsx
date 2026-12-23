"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import { Field, fieldCls } from "./Modal";

/** In API mode nothing is shown until the person has signed in. In demo mode it passes straight through. */
export function AuthGate({ children }: { children: ReactNode }) {
  const s = useSession();
  if (s.status === "loading") return <p className="box text-sm text-muted" role="status">Loading…</p>;
  if (s.mode === "api" && s.status === "signedOut") return <SignIn />;
  return <>{children}</>;
}

function SignIn() {
  const s = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setErr("");
    try {
      await fn();
    } catch (e) {
      if (e instanceof ApiError) {
        setErr(e.retryAfter ? `${e.message} Try again in ${e.retryAfter} seconds.` : e.message);
      } else {
        setErr("Could not reach the server. It may be starting up; wait a minute and try again.");
      }
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(() => s.signIn(email.trim(), password));
  };

  return (
    <div className="mx-auto max-w-md py-8">
      <h1 className="font-display text-3xl font-extrabold">Sign in</h1>
      <p className="mt-2 text-sm text-muted">Use your Portline account to see shipments and the fleet.</p>
      <form onSubmit={submit} className="box mt-6 flex flex-col gap-4" aria-label="Sign in">
        <Field id="si-email" label="Email"><input id="si-email" type="email" autoComplete="username" required className={fieldCls} value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field id="si-pass" label="Password"><input id="si-pass" type="password" autoComplete="current-password" required className={fieldCls} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {err && <p role="alert" className="text-sm" style={{ color: "var(--bad)" }}>{err}</p>}
        <button type="submit" className="pill-solid justify-center" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        {s.demoLoginOffered && (
          <>
            <p className="text-center text-xs text-muted">or</p>
            <button type="button" className="pill-btn justify-center" disabled={busy} onClick={() => void run(s.demoSignIn)}>Explore the read-only demo</button>
          </>
        )}
      </form>
    </div>
  );
}
