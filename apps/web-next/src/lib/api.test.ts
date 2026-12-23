import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClient } from "./api";

const store = new Map<string, string>();
vi.stubGlobal("sessionStorage", {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => void store.set(k, v),
  removeItem: (k: string) => void store.delete(k),
});

type Call = { url: string; method: string; headers: Headers; body: string | null };
let calls: Call[] = [];
let handler: (c: Call) => Response;
const json = (b: unknown, status = 200, h: Record<string, string> = {}) =>
  new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json", ...h } });

beforeEach(() => {
  store.clear();
  calls = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const c: Call = { url, method: init.method ?? "GET", headers: new Headers(init.headers), body: (init.body as string) ?? null };
    calls.push(c);
    return handler(c);
  });
});

const tokens = { access_token: "A1", refresh_token: "R1", token_type: "bearer" };
const me = { email: "ops@portline.demo", role: "ops" };
const authOk = (c: Call) => (c.url.endsWith("/auth/login") ? json(tokens) : c.url.endsWith("/auth/me") ? json(me) : json({}, 404));

describe("ApiClient sign-in", () => {
  it("logs in, loads the user and keeps the refresh token in sessionStorage", async () => {
    handler = authOk;
    const c = new ApiClient("http://api.test");
    const u = await c.login("ops@portline.demo", "x");
    expect(u).toEqual({ email: "ops@portline.demo", role: "ops" });
    expect(store.get("pl_refresh_token")).toBe("R1");
    expect(calls.find((x) => x.url.endsWith("/auth/me"))!.headers.get("Authorization")).toBe("Bearer A1");
  });
  it("shows the server message and Retry-After on a failed login", async () => {
    handler = () => json({ code: "rate_limited", message: "Too many attempts." }, 429, { "Retry-After": "30" });
    await expect(new ApiClient("http://api.test").login("a@b.c", "x")).rejects.toMatchObject({ message: "Too many attempts.", status: 429, retryAfter: 30 });
  });
  it("sends no Idempotency-Key on auth requests", async () => {
    handler = authOk;
    await new ApiClient("http://api.test").login("a@b.c", "x");
    expect(calls[0]!.headers.has("Idempotency-Key")).toBe(false);
  });
  it("logout clears the stored refresh token", async () => {
    handler = authOk;
    const c = new ApiClient("http://api.test");
    await c.login("a@b.c", "x");
    c.logout();
    expect(store.has("pl_refresh_token")).toBe(false);
  });
});

describe("ApiClient requests", () => {
  it("adds an Idempotency-Key to writes and none to reads", async () => {
    handler = (c) => (c.url.endsWith("/trucks") ? json([]) : json({ ok: true, msg: "Note added." }));
    const c = new ApiClient("http://api.test");
    await c.trucks();
    await c.addNote("IMP-1", "hello");
    expect(calls[0]!.headers.has("Idempotency-Key")).toBe(false);
    expect(calls[1]!.headers.get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
    expect(calls[1]!.method).toBe("POST");
  });
  it("refreshes once after a 401 and repeats the request with the same Idempotency-Key", async () => {
    store.set("pl_refresh_token", "R0");
    let first = true;
    handler = (c) => {
      if (c.url.endsWith("/auth/refresh")) return json({ access_token: "A2", refresh_token: "R2", token_type: "bearer" });
      if (first) {
        first = false;
        return json({ code: "unauthorized", message: "Expired" }, 401);
      }
      return json({ ok: true, msg: "Note added." });
    };
    const r = await new ApiClient("http://api.test").addNote("IMP-1", "hi");
    expect(r.ok).toBe(true);
    const posts = calls.filter((c) => c.url.endsWith("/notes"));
    expect(posts).toHaveLength(2);
    expect(posts[1]!.headers.get("Authorization")).toBe("Bearer A2");
    expect(posts[1]!.headers.get("Idempotency-Key")).toBe(posts[0]!.headers.get("Idempotency-Key"));
    expect(store.get("pl_refresh_token")).toBe("R2");
  });
  it("does not loop when the refresh token is rejected", async () => {
    store.set("pl_refresh_token", "bad");
    handler = (c) => (c.url.endsWith("/auth/refresh") ? json({ message: "no" }, 401) : json({ code: "unauthorized", message: "Expired" }, 401));
    const r = await new ApiClient("http://api.test").addNote("IMP-1", "hi");
    expect(r.ok).toBe(false);
    expect(store.has("pl_refresh_token")).toBe(false);
    expect(calls.filter((c) => c.url.endsWith("/notes"))).toHaveLength(1);
  });
});

describe("ApiClient actions", () => {
  it("maps region_mismatch to code 'region'", async () => {
    handler = () => json({ code: "region_mismatch", message: "Truck is in another region." }, 409);
    const r = await new ApiClient("http://api.test").assign("IMP-1", "T1", false);
    expect(r).toEqual({ ok: false, msg: "Truck is in another region.", code: "region" });
  });
  it("sends the override flag and trimmed reason only when a reason is given", async () => {
    handler = () => json({ ok: true, msg: "Assigned." });
    const c = new ApiClient("http://api.test");
    await c.assign("IMP-1", "T1", false);
    await c.assign("IMP-1", "T1", false, "  Customer asked for this truck  ");
    expect(JSON.parse(calls[0]!.body!)).toEqual({ truck_id: "T1", force: false });
    expect(JSON.parse(calls[1]!.body!)).toMatchObject({ region_override: true, region_override_reason: "Customer asked for this truck" });
  });
  it("turns { ok:false } into a failed result", async () => {
    handler = () => json({ ok: false, msg: "Truck is busy." });
    expect(await new ApiClient("http://api.test").releaseTruck("T1")).toMatchObject({ ok: false, msg: "Truck is busy." });
  });
  it("reports a network failure in plain words", async () => {
    handler = () => {
      throw new TypeError("fetch failed");
    };
    const r = await new ApiClient("http://api.test").setStatus("IMP-1", "Customs", "");
    expect(r.ok).toBe(false);
    expect(r.msg).toMatch(/reach the server/i);
  });
  it("encodes references in the path", async () => {
    handler = () => json({ ok: true, msg: "ok" });
    await new ApiClient("http://api.test").releaseShipment("A/B 1");
    expect(calls[0]!.url).toBe("http://api.test/shipments/A%2FB%201/release");
  });
});

describe("ApiClient reads", () => {
  it("pages through shipments until total is reached", async () => {
    const row = (n: number) => ({ ref: `IMP-${n}`, type: "Import", status: "Customs", cust: "A", origin: "X", dest: "Y", port: "Mumbai", cargo: "c", eta: "2026-12-30" });
    handler = (c) => {
      const page = Number(new URL(c.url).searchParams.get("page"));
      return json({ items: page === 1 ? [row(1), row(2)] : [row(3)], total: 3, page, page_size: 2 });
    };
    const r = await new ApiClient("http://api.test").shipments();
    expect(r.rows.map((x) => x.ref)).toEqual(["IMP-1", "IMP-2", "IMP-3"]);
    expect(calls).toHaveLength(2);
  });
});

describe("ApiClient driver calls", () => {
  it("posts a milestone to /jobs/{ref}/events with source, payload and location", async () => {
    handler = () => json({ id: "e1" }, 201);
    const r = await new ApiClient("http://api.test").recordEvent("IMP-1", "truck.departed_pickup", { stage: "departed" }, { lat: 19.07, lng: 72.87 });
    expect(r.ok).toBe(true);
    const c = calls[0]!;
    expect(c.url).toBe("http://api.test/jobs/IMP-1/events");
    expect(c.headers.has("Idempotency-Key")).toBe(true);
    expect(JSON.parse(c.body!)).toMatchObject({ type: "truck.departed_pickup", source: "driver", payload: { stage: "departed" }, location: { lat: 19.07, lng: 72.87 } });
  });
  it("shows the server's reason when a step is out of order", async () => {
    handler = () => json({ code: "invalid_transition", message: "'Arrived at pickup' cannot be recorded after a later milestone." }, 409);
    const r = await new ApiClient("http://api.test").recordEvent("IMP-1", "truck.arrived_pickup", {});
    expect(r).toMatchObject({ ok: false, code: "invalid_transition" });
    expect(r.msg).toMatch(/cannot be recorded/);
  });
  it("uploads the POD file first, then records pod.uploaded with the document id", async () => {
    handler = (c) => (c.url.endsWith("/documents") ? json({ id: "doc-9", scanStatus: "clean" }, 201) : json({ id: "e2" }, 201));
    const f = new File(["x"], "pod.jpg", { type: "image/jpeg" });
    const r = await new ApiClient("http://api.test").uploadPod("IMP-1", f);
    expect(r.ok).toBe(true);
    expect(calls.map((c) => new URL(c.url).pathname)).toEqual(["/shipments/IMP-1/documents", "/jobs/IMP-1/events"]);
    expect(JSON.parse(calls[1]!.body!).payload.document_id).toBe("doc-9");
  });
});

describe("ApiClient uploadPod when the scan is not clean", () => {
  it("says the file was uploaded but the event was refused", async () => {
    handler = (c) => (c.url.endsWith("/documents") ? json({ id: "d1" }, 201) : json({ code: "pod_document_required", message: "A proof-of-delivery event needs a clean POD." }, 409));
    const r = await new ApiClient("http://api.test").uploadPod("IMP-1", new File(["x"], "pod.jpg"));
    expect(r.ok).toBe(false);
    expect(r.msg).toMatch(/file was uploaded, but/);
  });
});

describe("ApiClient outbox", () => {
  const row = { event_id: "11111111-2222-3333-4444-555555555555", event_type: "truck.departed_pickup", job_ref: "IMP-1", status: "failed", attempts: 5, last_error: "timeout", created_at: "2026-12-23T00:00:00Z", payload: {} };
  it("lists with an optional status filter and omits it for All", async () => {
    handler = () => json([row]);
    const c = new ApiClient("http://api.test");
    expect((await c.outbox("failed"))[0]!.attempts).toBe(5);
    await c.outbox("All");
    expect(calls[0]!.url).toBe("http://api.test/admin/outbox?status=failed");
    expect(calls[1]!.url).toBe("http://api.test/admin/outbox");
  });
  it("shows the server's reason when a replay is refused", async () => {
    handler = () => json({ code: "not_replayable", message: "Not sent: Maritera has no published schema." }, 409);
    const r = await new ApiClient("http://api.test").replayOutbox(row.event_id);
    expect(r).toMatchObject({ ok: false, code: "not_replayable" });
  });
  it("reports how many events a dispatch sent", async () => {
    handler = () => json({ dispatched: 3 });
    expect((await new ApiClient("http://api.test").dispatchOutbox()).msg).toBe("3 events sent.");
    handler = () => json({ dispatched: 0 });
    expect((await new ApiClient("http://api.test").dispatchOutbox()).msg).toMatch(/Nothing was waiting/);
  });
});
