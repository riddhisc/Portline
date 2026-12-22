"use client";

import { useCallback } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addMaintenance, addNote, assignTruck, releaseShipment, releaseTruck, saveDriver, setMaintenance,
  setShipmentStatus, suggestTruck, type MaintStatus, type OpResult, type OpState, type Truck,
} from "./fleet";
import { loadTrucks, putTruck } from "./fleetStore";
import { saveShipments, type LoadResult } from "./store";
import { SHIP_KEY } from "./useShipments";
import { todayISO } from "./domain";
import type { Status } from "./types";

const TRUCKS_KEY = ["trucks"] as const;

/**
 * Fleet reads plus every action that changes trucks or shipments. Each action runs a pure rule from
 * fleet.ts on the current data, then saves the trucks (browser database) and shipments (local storage).
 * When the API adapter is ported, only this file changes.
 */
export function useFleet() {
  const qc = useQueryClient();
  const q = useQuery<Truck[]>({ queryKey: TRUCKS_KEY, queryFn: loadTrucks, staleTime: Infinity });

  const apply = useCallback(
    (fn: (s: OpState) => OpResult): OpResult => {
      const trucks = qc.getQueryData<Truck[]>(TRUCKS_KEY) ?? [];
      const shipments = qc.getQueryData<LoadResult>(SHIP_KEY)?.rows ?? [];
      const r = fn({ trucks, shipments });
      if (r.ok || r.touched.length || r.state.shipments !== shipments) {
        qc.setQueryData(TRUCKS_KEY, r.state.trucks);
        qc.setQueryData<LoadResult>(SHIP_KEY, { rows: r.state.shipments, skipped: 0 });
        saveShipments(r.state.shipments);
        for (const id of r.touched) {
          const t = r.state.trucks.find((x) => x.id === id);
          if (t) void putTruck(t);
        }
      }
      return r;
    },
    [qc],
  );

  return {
    trucks: q.data ?? [],
    loading: q.isPending,
    assign: (ref: string, id: string, force = false, why?: string) => apply((s) => assignTruck(s, ref, id, force, why)),
    releaseTruckById: (id: string) => apply((s) => releaseTruck(s, id)),
    releaseFromShipment: (ref: string, why?: string) => apply((s) => releaseShipment(s, ref, why)),
    autoAssign: (ref: string) =>
      apply((s) => {
        const t = suggestTruck(s, ref);
        return t ? assignTruck(s, ref, t.id) : { ok: false, msg: "No free truck matches this shipment's vehicle type, load and region.", state: s, touched: [] };
      }),
    addMaintenance: (id: string, r: { date: string; type: string; status: MaintStatus; notes: string; cost: string }) => apply((s) => addMaintenance(s, id, r)),
    setMaintenance: (id: string, mid: string, st: MaintStatus) => apply((s) => setMaintenance(s, id, mid, st)),
    saveDriver: (id: string, name: string, phone: string, license: string) => apply((s) => saveDriver(s, id, name, phone, license)),
    setStatus: (ref: string, st: Status, note: string) => apply((s) => setShipmentStatus(s, ref, st, note, todayISO())),
    addNote: (ref: string, txt: string) => apply((s) => addNote(s, ref, txt)),
  };
}
