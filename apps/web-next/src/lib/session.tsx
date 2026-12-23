"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiClient, type User } from "./api";
import { apiUrl } from "./config";

type Status = "loading" | "signedOut" | "ready";
interface Session {
  /** demo: data stays in this browser. api: data comes from the Portline API after signing in. */
  mode: "demo" | "api";
  status: Status;
  user: User | null;
  /** only admin and ops can change data */
  canWrite: boolean;
  /** drivers may record milestones on their own job even though they cannot edit data */
  canDrive: boolean;
  client: ApiClient | null;
  demoLoginOffered: boolean | null;
  signIn: (email: string, password: string) => Promise<void>;
  demoSignIn: () => Promise<void>;
  signOut: () => void;
}

const Ctx = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  // The address is only known in the browser (it comes from /config.js), so the first render is always demo-safe.
  const [client, setClient] = useState<ApiClient | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<User | null>(null);
  const [demoLoginOffered, setOffered] = useState<boolean | null>(null);

  useEffect(() => {
    const url = apiUrl();
    if (!url) {
      setStatus("ready");
      return;
    }
    const c = new ApiClient(url);
    setClient(c);
    void c.options().then((o) => setOffered(o.demoLogin));
    void c.restore().then((u) => {
      setUser(u);
      setStatus(u ? "ready" : "signedOut");
    });
  }, []);

  const finish = useCallback(
    (u: User) => {
      qc.clear();
      setUser(u);
      setStatus("ready");
    },
    [qc],
  );
  const signIn = useCallback(async (email: string, password: string) => finish(await client!.login(email, password)), [client, finish]);
  const demoSignIn = useCallback(async () => finish(await client!.demoLogin()), [client, finish]);
  const signOut = useCallback(() => {
    client?.logout();
    qc.clear();
    setUser(null);
    setStatus("signedOut");
  }, [client, qc]);

  const value = useMemo<Session>(
    () => ({
      mode: client ? "api" : "demo",
      status,
      user,
      canWrite: client ? user?.role === "admin" || user?.role === "ops" : true,
      canDrive: client ? user?.role === "admin" || user?.role === "ops" || user?.role === "driver" : true,
      client,
      demoLoginOffered,
      signIn,
      demoSignIn,
      signOut,
    }),
    [client, status, user, demoLoginOffered, signIn, demoSignIn, signOut],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): Session {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession must be used inside SessionProvider");
  return s;
}
