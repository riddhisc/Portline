"use client";

import { useCallback } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { loadDocKinds } from "./docs";
import { backupShipments, loadBackup, loadShipments, saveShipments, type LoadResult } from "./store";
import { importCsv, type ImportReport } from "./csv";
import { demoShipments, seedShipments } from "./seed";
import { todayISO } from "./domain";
import type { Shipment } from "./types";

export const SHIP_KEY = ["shipments"] as const;
const DOCS_KEY = ["doc-kinds"] as const;

/**
 * All shipment reads and writes go through here. Today the data lives in this browser (localStorage, shared
 * with the current Portline app). When the API adapter is ported, only these functions change.
 */
export function useShipments() {
  const qc = useQueryClient();
  const q = useQuery<LoadResult>({ queryKey: SHIP_KEY, queryFn: async () => loadShipments(), staleTime: Infinity });
  const docs = useQuery({ queryKey: DOCS_KEY, queryFn: loadDocKinds, staleTime: Infinity });

  const write = useCallback(
    (rows: Shipment[]) => {
      const ok = saveShipments(rows);
      qc.setQueryData<LoadResult>(SHIP_KEY, { rows, skipped: 0 });
      return ok;
    },
    [qc],
  );

  const importFile = useMutation<{ report: ImportReport; saved: boolean }, Error, string>({
    mutationFn: async (text) => {
      const cur = qc.getQueryData<LoadResult>(SHIP_KEY)?.rows ?? [];
      const { report, added } = importCsv(text, cur, todayISO(), new Date().toISOString());
      if (!added.length) return { report, saved: true };
      backupShipments(cur);
      return { report, saved: write([...added, ...cur]) };
    },
  });

  const undoImport = useCallback(() => {
    const b = loadBackup();
    if (b) write(b);
    return !!b;
  }, [write]);

  const reset = useCallback(() => write(seedShipments(todayISO())), [write]);
  const addDemo = useCallback(() => {
    const cur = qc.getQueryData<LoadResult>(SHIP_KEY)?.rows ?? [];
    if (cur.some((r) => r.ref.startsWith("DEMO-"))) return;
    write([...demoShipments(todayISO()), ...cur]);
  }, [qc, write]);

  return {
    rows: q.data?.rows ?? [],
    skipped: q.data?.skipped ?? 0,
    loading: q.isPending,
    docKinds: docs.data ?? {},
    importFile,
    undoImport,
    reset,
    addDemo,
  };
}
