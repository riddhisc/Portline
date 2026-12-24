"use client";

import { useCallback } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addHistory, addMaintenance, addNote, assignTruck, releaseShipment, releaseTruck, saveDriver, setMaintenance,
  setShipmentStatus, suggestTruck, type MaintStatus, type OpResult, type OpState, type Truck,
} from "./fleet";
import { loadTrucks, putTruck } from "./fleetStore";
import { saveShipments, type LoadResult } from "./store";
import { keyFor } from "./useShipments";
import { useSession } from "./session";
import type { ActionResult } from "./api";
import { todayISO } from "./domain";
import { demoMilestone, type Stage } from "./driver";
import type { Status } from "./types";

type Loc = { lat: number; lng: number } | null;
type Maint = { date: string; type: string; status: MaintStatus; notes: string; cost: string };

/**
 * Fleet reads plus every action that changes trucks or shipments. Every action is async and returns
 * { ok, msg, code? }.
 * Demo mode: a pure rule from fleet.ts runs on the current data, then trucks (browser database) and
 * shipments (local storage) are saved.
 * API mode: the request goes to the API, which enforces the rules, then shipments and trucks are refetched.
 */
export function useFleet() {
  const qc = useQueryClient();
  const { mode, client, status } = useSession();
  const api = mode === "api";
  const SK = keyFor(mode, "shipments");
  const TK = keyFor(mode, "trucks");
  const q = useQuery<Truck[]>({
    queryKey: TK,
    queryFn: async () => (api ? client!.trucks() : loadTrucks()),
    enabled: status === "ready",
    staleTime: api ? 15_000 : Infinity,
  });

  const local = useCallback(
    async (fn: (s: OpState) => OpResult): Promise<ActionResult> => {
      const trucks = qc.getQueryData<Truck[]>(TK) ?? [];
      const shipments = qc.getQueryData<LoadResult>(SK)?.rows ?? [];
      const r = fn({ trucks, shipments });
      if (r.ok || r.touched.length || r.state.shipments !== shipments) {
        qc.setQueryData(TK, r.state.trucks);
        qc.setQueryData<LoadResult>(SK, { rows: r.state.shipments, skipped: 0 });
        saveShipments(r.state.shipments);
        for (const id of r.touched) {
          const t = r.state.trucks.find((x) => x.id === id);
          if (t) void putTruck(t);
        }
      }
      return { ok: r.ok, msg: r.msg, code: r.code };
    },
    [qc, SK, TK],
  );
  const remote = useCallback(
    async (run: () => Promise<ActionResult>): Promise<ActionResult> => {
      const r = await run();
      // refetch even on failure: the server may know something we do not (someone else assigned the truck)
      await Promise.all([qc.invalidateQueries({ queryKey: ["shipments"] }), qc.invalidateQueries({ queryKey: ["trucks"] })]);
      return r;
    },
    [qc],
  );

  const c = client;
  return {
    mode,
    trucks: q.data ?? [],
    loading: q.isPending && status === "ready",
    error: q.isError ? (q.error instanceof Error ? q.error.message : "Could not load the fleet.") : "",
    retry: () => void q.refetch(),
    assign: (ref: string, id: string, force = false, why?: string) =>
      api ? remote(() => c!.assign(ref, id, force, why)) : local((s) => assignTruck(s, ref, id, force, why)),
    releaseTruckById: (id: string) => (api ? remote(() => c!.releaseTruck(id)) : local((s) => releaseTruck(s, id))),
    releaseFromShipment: (ref: string, why?: string) =>
      api ? remote(() => c!.releaseShipment(ref)) : local((s) => releaseShipment(s, ref, why)),
    autoAssign: (ref: string) => {
      const s: OpState = { trucks: qc.getQueryData<Truck[]>(TK) ?? [], shipments: qc.getQueryData<LoadResult>(SK)?.rows ?? [] };
      const t = suggestTruck(s, ref);
      if (!t) return Promise.resolve<ActionResult>({ ok: false, msg: "No free truck matches this shipment's vehicle type, load and region." });
      return api ? remote(() => c!.assign(ref, t.id, false)) : local((st) => assignTruck(st, ref, t.id));
    },
    addMaintenance: (id: string, r: Maint) => (api ? remote(() => c!.addMaintenance(id, r)) : local((s) => addMaintenance(s, id, r))),
    setMaintenance: (id: string, mid: string, st: MaintStatus) =>
      api ? remote(() => c!.setMaintenance(id, mid, st)) : local((s) => setMaintenance(s, id, mid, st)),
    saveDriver: (id: string, name: string, phone: string, license: string) =>
      api
        ? remote(() => c!.saveDriver(id, { name, phone, license, user_id: (qc.getQueryData<Truck[]>(TK) ?? []).find((t) => t.id === id)?.driver.user_id ?? null }))
        : local((s) => saveDriver(s, id, name, phone, license)),
    setStatus: (ref: string, st: Status, note: string) =>
      api ? remote(() => c!.setStatus(ref, st, note)) : local((s) => setShipmentStatus(s, ref, st, note, todayISO())),
    milestone: (ref: string, stage: Stage, loc?: Loc, extra?: Record<string, unknown>) => {
      const o = (qc.getQueryData<LoadResult>(SK)?.rows ?? []).find((r) => r.ref === ref);
      return api
        ? remote(() => c!.recordEvent(ref, stage.event, { stage: stage.id, truck_id: o?.truckId ?? null, truck_name: o?.truckName ?? null, ...extra }, loc))
        : local((s) => demoMilestone(s, ref, stage, todayISO()));
    },
    uploadPod: (ref: string, file: File, loc?: Loc) =>
      api
        ? remote(() => c!.uploadPod(ref, file, loc))
        : local((s) => {
            const r = addHistory(s, ref, `Proof of delivery noted: ${file.name} (demo mode: the file itself is not stored)`);
            return { ...r, msg: `Noted ${file.name}. In demo mode the file is not stored, only a line in the history.` };
          }),
    addNote: (ref: string, txt: string) => (api ? remote(() => c!.addNote(ref, txt)) : local((s) => addNote(s, ref, txt))),
  };
}
