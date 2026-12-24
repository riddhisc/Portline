import { z } from "zod";
import { migrateTruck, type MaintStatus, type Truck } from "./fleet";
import { normalizeShipments, type LoadResult } from "./store";
import type { Shipment, Status } from "./types";

export type Role = "admin" | "ops" | "driver" | "viewer";
export interface User {
  email: string;
  role: Role;
}
export interface ActionResult {
  ok: boolean;
  msg: string;
  /** "region" means the region rule blocked it and a written reason would allow it */
  code?: string;
}

export interface OutboxEvent {
  event_id: string;
  event_type: string;
  job_ref: string;
  status: string;
  attempts: number;
  last_error: string | null;
  created_at: string;
  delivered_at: string | null;
  payload: Record<string, unknown>;
}
const OutboxRow = z.looseObject({
  event_id: z.string(), event_type: z.string(), job_ref: z.string(), status: z.string(), attempts: z.number(),
  last_error: z.string().nullable().default(null), created_at: z.string().default(""), delivered_at: z.string().nullable().default(null),
  payload: z.record(z.string(), z.unknown()).default({}),
});

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code = "",
    readonly retryAfter = 0,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const REFRESH_KEY = "pl_refresh_token"; // same key as the current app, so one sign-in covers both
const getRefresh = () => {
  try {
    return sessionStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
};
const setRefresh = (v: string | null) => {
  try {
    if (v) sessionStorage.setItem(REFRESH_KEY, v);
    else sessionStorage.removeItem(REFRESH_KEY);
  } catch {
    /* the session just will not survive a reload */
  }
};

const TokenPair = z.object({ access_token: z.string(), refresh_token: z.string() });
const UserSchema = z.object({ email: z.string(), role: z.enum(["admin", "ops", "driver", "viewer"]) });
const Page = z.object({ items: z.array(z.unknown()), total: z.number() });
const Action = z.object({ ok: z.boolean(), msg: z.string() });
const DocList = z.array(z.object({ kind: z.string() }));
const TruckRow = z.looseObject({
  id: z.string(),
  name: z.string(),
  cat: z.string().default("Container truck"),
  cap: z.string().default(""),
  status: z.enum(["Available", "In use", "Maintenance"]).catch("Available"),
  region: z.string().default(""),
  job: z.string().default(""),
  driver: z.looseObject({ name: z.string().default(""), phone: z.string().default(""), license: z.string().default("") }).default({ name: "", phone: "", license: "" }),
  assign: z.looseObject({ ref: z.string(), at: z.string().default("") }).nullable().default(null),
  maint: z.array(z.looseObject({ id: z.string(), date: z.string(), type: z.string(), status: z.string(), notes: z.string().default(""), cost: z.string().default("") })).default([]),
  log: z.array(z.object({ t: z.string(), e: z.string() })).default([]),
});

/** Region problems come back as `region_mismatch`; the screens treat that as "ask for a written reason". */
const mapCode = (c: string) => (c === "region_mismatch" ? "region" : c);

export class ApiClient {
  private access: string | null = null;
  user: User | null = null;

  constructor(readonly base: string) {}

  /* ---------- transport ---------- */
  private async send(path: string, init: RequestInit = {}, retried = false): Promise<Response> {
    const method = (init.method ?? "GET").toUpperCase();
    const headers = new Headers(init.headers);
    if (!path.startsWith("/auth/") && method !== "GET" && !headers.has("Idempotency-Key") && typeof crypto !== "undefined" && crypto.randomUUID) {
      headers.set("Idempotency-Key", crypto.randomUUID()); // one key per user action, reused on the refresh retry
    }
    if (this.access) headers.set("Authorization", `Bearer ${this.access}`);
    const res = await fetch(this.base + path, { ...init, headers });
    if (res.status === 401 && !retried && !path.startsWith("/auth/") && getRefresh() && (await this.refresh())) {
      return this.send(path, { ...init, headers: Object.fromEntries(headers) }, true);
    }
    if (!res.ok) throw await this.toError(res);
    return res;
  }
  private async toError(res: Response): Promise<ApiError> {
    let msg = `Request failed (${res.status})`;
    let code = "";
    try {
      const d = (await res.json()) as { message?: string; code?: string };
      if (d?.message) msg = d.message;
      if (d?.code) code = d.code;
    } catch {
      /* not JSON */
    }
    return new ApiError(msg, res.status, code, parseInt(res.headers.get("Retry-After") ?? "0", 10) || 0);
  }
  private async json<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
    const res = await this.send(path, init);
    return schema.parse(await res.json());
  }
  private init(body?: unknown, method = "POST"): RequestInit {
    return { method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) };
  }

  /* ---------- session ---------- */
  private async refresh(): Promise<boolean> {
    const rt = getRefresh();
    if (!rt) return false;
    try {
      const res = await fetch(`${this.base}/auth/refresh`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: rt }) });
      if (!res.ok) {
        setRefresh(null);
        this.access = null;
        return false;
      }
      const p = TokenPair.parse(await res.json());
      this.access = p.access_token;
      setRefresh(p.refresh_token);
      return true;
    } catch {
      return false;
    }
  }
  private async finishSignIn(res: Response): Promise<User> {
    if (!res.ok) throw await this.toError(res);
    const p = TokenPair.parse(await res.json());
    this.access = p.access_token;
    setRefresh(p.refresh_token);
    this.user = await this.json("/auth/me", UserSchema);
    return this.user;
  }
  /** Restores a session from the saved refresh token. Null means the person must sign in. */
  async restore(): Promise<User | null> {
    if (!getRefresh() || !(await this.refresh())) return null;
    try {
      this.user = await this.json("/auth/me", UserSchema);
      return this.user;
    } catch {
      return null;
    }
  }
  login(email: string, password: string): Promise<User> {
    return fetch(`${this.base}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) }).then((r) => this.finishSignIn(r));
  }
  demoLogin(): Promise<User> {
    return fetch(`${this.base}/auth/demo-login`, { method: "POST" }).then((r) => this.finishSignIn(r));
  }
  async options(): Promise<{ demoLogin: boolean | null }> {
    try {
      const r = await fetch(`${this.base}/auth/options`);
      if (r.ok) return { demoLogin: !!((await r.json()) as { demo_login?: boolean }).demo_login };
    } catch {
      /* unreachable: the sign-in screen will say so on submit */
    }
    return { demoLogin: null };
  }
  logout() {
    this.access = null;
    this.user = null;
    setRefresh(null);
  }

  /* ---------- reads ---------- */
  async shipments(): Promise<LoadResult> {
    const all: unknown[] = [];
    for (let page = 1; page <= 40; page++) {
      const d = await this.json(`/shipments?page=${page}&page_size=500`, Page);
      all.push(...d.items);
      if (all.length >= d.total || d.items.length === 0) break;
    }
    return normalizeShipments(all);
  }
  async trucks(): Promise<Truck[]> {
    const rows = await this.json("/trucks", z.array(z.unknown()));
    const now = new Date().toISOString();
    return rows.flatMap((r) => {
      const p = TruckRow.safeParse(r);
      return p.success ? [migrateTruck(p.data as unknown as Truck, now)] : [];
    });
  }
  /** Which document kinds each shipment has. Fetched a few at a time; a failed shipment counts as none. */
  async docKinds(refs: string[]): Promise<Record<string, string[]>> {
    const out: Record<string, string[]> = {};
    const queue = [...refs];
    await Promise.all(
      Array.from({ length: 4 }, async () => {
        while (queue.length) {
          const ref = queue.shift()!;
          try {
            out[ref] = (await this.json(`/shipments/${encodeURIComponent(ref)}/documents`, DocList)).map((d) => d.kind);
          } catch {
            out[ref] = [];
          }
        }
      }),
    );
    return out;
  }

  /* ---------- writes: each returns a plain result the screens can show ---------- */
  private async act(run: () => Promise<string>): Promise<ActionResult> {
    try {
      return { ok: true, msg: await run() };
    } catch (e) {
      if (e instanceof ApiError) return { ok: false, msg: e.message, code: mapCode(e.code) };
      return { ok: false, msg: "Could not reach the server. Check your connection and try again." };
    }
  }
  private actionMsg = async (path: string, init: RequestInit, fallback: string) => {
    const a = await this.json(path, Action, init);
    if (!a.ok) throw new ApiError(a.msg, 400);
    return a.msg || fallback;
  };
  private e = encodeURIComponent;

  assign(ref: string, truckId: string, force: boolean, why?: string) {
    const body: Record<string, unknown> = { truck_id: truckId, force };
    if (why?.trim()) Object.assign(body, { region_override: true, region_override_reason: why.trim() });
    return this.act(() => this.actionMsg(`/shipments/${this.e(ref)}/assign`, this.init(body), "Vehicle assigned."));
  }
  releaseShipment(ref: string) {
    return this.act(() => this.actionMsg(`/shipments/${this.e(ref)}/release`, { method: "POST" }, "Vehicle released."));
  }
  releaseTruck(id: string) {
    return this.act(() => this.actionMsg(`/trucks/${this.e(id)}/release`, { method: "POST" }, "Truck released."));
  }
  saveDriver(id: string, d: { name: string; phone: string; license: string; user_id?: string | null }) {
    return this.act(async () => {
      await this.send(`/trucks/${this.e(id)}/driver`, this.init(d, "PUT"));
      return "Driver details saved.";
    });
  }
  addMaintenance(id: string, r: { date: string; type: string; status: MaintStatus; notes: string; cost: string }) {
    return this.act(async () => {
      await this.send(`/trucks/${this.e(id)}/maintenance`, this.init(r));
      return "Maintenance record added.";
    });
  }
  setMaintenance(id: string, mid: string, status: MaintStatus) {
    return this.act(async () => {
      await this.send(`/trucks/${this.e(id)}/maintenance/${this.e(mid)}`, this.init({ status }, "PATCH"));
      return `Maintenance marked ${status.toLowerCase()}.`;
    });
  }
  setStatus(ref: string, status: Status, note: string) {
    return this.act(async () => {
      await this.send(`/shipments/${this.e(ref)}/status`, this.init({ status, note }));
      return `Status updated to ${status}.`;
    });
  }
  addNote(ref: string, txt: string) {
    return this.act(async () => {
      await this.send(`/shipments/${this.e(ref)}/notes`, this.init({ txt }));
      return "Note added.";
    });
  }
  /** Records a driver milestone (or other tracking event) for a job. Coordinates, when shared, ride along. */
  recordEvent(ref: string, type: string, payload: Record<string, unknown>, loc?: { lat: number; lng: number } | null) {
    const body: Record<string, unknown> = { type, occurred_at: new Date().toISOString(), source: "driver", payload };
    if (loc) body.location = loc;
    return this.act(async () => {
      await this.send(`/jobs/${this.e(ref)}/events`, this.init(body));
      return "Recorded.";
    });
  }
  /** Uploads a proof-of-delivery file, then tells the API about it. The API only accepts the event once the scan says clean. */
  uploadPod(ref: string, file: File, loc?: { lat: number; lng: number } | null) {
    return this.act(async () => {
      const fd = new FormData();
      fd.append("kind", "Proof of delivery");
      fd.append("file", file);
      const doc = await this.json(`/shipments/${this.e(ref)}/documents`, z.object({ id: z.string(), scanStatus: z.string().optional() }).loose(), { method: "POST", body: fd });
      const ev: Record<string, unknown> = { type: "pod.uploaded", occurred_at: new Date().toISOString(), source: "driver", payload: { document_id: doc.id, filename: file.name } };
      if (loc) ev.location = loc;
      try {
        await this.send(`/jobs/${this.e(ref)}/events`, this.init(ev));
      } catch (e) {
        if (e instanceof ApiError) throw new ApiError(`The file was uploaded, but the proof of delivery is not recorded yet. ${e.message}`, e.status, e.code, e.retryAfter);
        throw e;
      }
      return `Proof of delivery uploaded: ${file.name}.`;
    });
  }
  /** Admin only. The newest 100 events, optionally one status. */
  async outbox(status?: string): Promise<OutboxEvent[]> {
    const q = status && status !== "All" ? `?status=${this.e(status)}` : "";
    return this.json(`/admin/outbox${q}`, z.array(OutboxRow));
  }
  /** Queues an event again. `supply` fills in required values that were missing (only allowed for "not sent" events). */
  replayOutbox(id: string, supply?: Record<string, string>) {
    return this.act(async () => {
      await this.send(`/admin/outbox/${this.e(id)}/replay`, supply && Object.keys(supply).length ? this.init({ supply }, "POST") : { method: "POST" });
      return supply && Object.keys(supply).length ? "Details added. The event was queued and a send was tried." : "Event queued again and a send was tried.";
    });
  }
  dispatchOutbox() {
    return this.act(async () => {
      const r = await this.json("/admin/outbox/dispatch", z.object({ dispatched: z.number() }), { method: "POST" });
      return r.dispatched ? `${r.dispatched} event${r.dispatched === 1 ? "" : "s"} sent.` : "Nothing was waiting to be sent.";
    });
  }
  /** Sends imported rows to the server in one request. */
  bulkImport(rows: Shipment[]) {
    const items = rows.map((o) => ({
      ref: o.ref, type: o.type, status: o.status, cust: o.cust, contact: o.contact, email: o.email, phone: o.phone,
      origin: o.origin, dest: o.dest, port: o.port, region: o.region ?? null, cargo: o.cargo, hs: o.hs,
      weight: String(o.weight ?? ""), pkgs: String(o.pkgs ?? ""), truckType: o.truckType, eta: o.eta,
      actual: o.actual, delay: o.delay, flags: o.flags, history: o.history,
    }));
    return this.act(async () => {
      const r = await this.json("/shipments/bulk", z.object({ added: z.number() }), this.init({ shipments: items }));
      return `${r.added} shipment${r.added === 1 ? "" : "s"} saved to the server.`;
    });
  }
}
