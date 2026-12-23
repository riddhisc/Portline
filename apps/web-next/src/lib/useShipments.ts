"use client";

import { useCallback } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { loadDocKinds } from "./docs";
import { backupShipments, loadBackup, loadShipments, saveShipments, type LoadResult } from "./store";
import { importCsv, type ImportReport } from "./csv";
import { demoShipments, seedShipments } from "./seed";
import { todayISO } from "./domain";
import { useSession } from "./session";
import type { Shipment } from "./types";

export const SHIP_KEY = ["shipments"] as const;
export const keyFor = (mode: string, name: string) => [name, mode] as const;

/**
 * All shipment reads and writes go through here.
 * Demo mode: data lives in this browser (localStorage, shared with the current Portline app).
 * API mode: the Portline API is the source of truth and every change is refetched after it succeeds.
 */
export function useShipments() {
  const qc = useQueryClient();
  const { mode, client, status } = useSession();
  const api = mode === "api";
  const live = status === "ready";

  const q = useQuery<LoadResult>({
    queryKey: keyFor(mode, "shipments"),
    queryFn: async () => (api ? client!.shipments() : loadShipments()),
    enabled: live,
    staleTime: api ? 15_000 : Infinity,
  });
  const refs = (q.data?.rows ?? []).filter((r) => r.status !== "Delivered").map((r) => r.ref);
  const docs = useQuery({
    queryKey: ["doc-kinds", mode, refs.join("|")],
    queryFn: async () => (api ? client!.docKinds(refs) : loadDocKinds()),
    enabled: live && (!api || q.isSuccess),
    staleTime: api ? 60_000 : Infinity,
  });

  const write = useCallback(
    (rows: Shipment[]) => {
      const ok = saveShipments(rows);
      qc.setQueryData<LoadResult>(keyFor("demo", "shipments"), { rows, skipped: 0 });
      return ok;
    },
    [qc],
  );

  /** Saves new shipments: to the server in API mode, to this browser in demo mode. */
  const commit = async (added: Shipment[], cur: Shipment[]): Promise<{ saved: boolean; error?: string }> => {
    if (api) {
      const r = await client!.bulkImport(added);
      if (!r.ok) return { saved: false, error: r.msg };
      await qc.invalidateQueries({ queryKey: ["shipments"] });
      return { saved: true };
    }
    backupShipments(cur);
    return { saved: write([...added, ...cur]) };
  };
  const current = () => qc.getQueryData<LoadResult>(keyFor(mode, "shipments"))?.rows ?? [];

  const importFile = useMutation<{ report: ImportReport; saved: boolean; error?: string }, Error, string>({
    mutationFn: async (text) => {
      const cur = current();
      const { report, added } = importCsv(text, cur, todayISO(), new Date().toISOString());
      if (!added.length) return { report, saved: true };
      const r = await commit(added, cur);
      return r.error ? { report: { ...report, added: 0 }, ...r } : { report, ...r };
    },
  });
  const addRows = useMutation<{ saved: boolean; error?: string }, Error, Shipment[]>({
    mutationFn: async (added) => (added.length ? commit(added, current()) : { saved: true }),
  });

  const undoImport = useCallback(() => {
    const b = loadBackup();
    if (b) write(b);
    return !!b;
  }, [write]);
  const reset = useCallback(() => write(seedShipments(todayISO())), [write]);
  const addDemo = useCallback(() => {
    const cur = qc.getQueryData<LoadResult>(keyFor("demo", "shipments"))?.rows ?? [];
    if (cur.some((r) => r.ref.startsWith("DEMO-"))) return;
    write([...demoShipments(todayISO()), ...cur]);
  }, [qc, write]);

  return {
    mode,
    rows: q.data?.rows ?? [],
    skipped: q.data?.skipped ?? 0,
    loading: q.isPending && live,
    error: q.isError ? (q.error instanceof Error ? q.error.message : "Could not load shipments.") : "",
    retry: () => void q.refetch(),
    docKinds: docs.data ?? {},
    importFile,
    addRows,
    undoImport,
    reset,
    addDemo,
  };
}
