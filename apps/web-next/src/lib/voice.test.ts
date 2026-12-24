// Ported from the current site's voice tests (legacy/tests/voice.test.js). Transcripts are written the way a
// browser speech recogniser might return them. These tests measure the command logic, not microphone accuracy.
import { describe, expect, it } from "vitest";
import { createSession, normalize, numberSpans, spelledCodes, type VoiceJob, type VoiceReply } from "./voice";

const J1: VoiceJob = { ref: "JOB-E792C6", job_ref: "JOB-2026-000086", cust: "Sahyadri Exports Pvt Ltd", status: "Ordered" };
const J2: VoiceJob = { ref: "IMP-1042", job_ref: "JOB-2026-000087", cust: "Vega Auto Parts", status: "In transit" };
const J3: VoiceJob = { ref: "EXP-2210", job_ref: "JOB-2026-000186", cust: "Konkan Spices", status: "Ordered" };
const A: VoiceJob = { ref: "A-1", job_ref: "JOB-2026-000086", cust: "North Cargo", status: "Ordered" };
const B: VoiceJob = { ref: "B-1", job_ref: "JOB-2025-000086", cust: "South Cargo", status: "Ordered" };
const std = [J1, J2, J3];
const mk = (jobs: VoiceJob[], current: string, clock = { t: 1_000_000 }, allowed?: (s: never) => boolean) =>
  ({ s: createSession({ jobs: () => jobs, current: () => current, now: () => clock.t, allowed: allowed as never }), clock });

describe("helpers", () => {
  it("normalizes punctuation, case and 'pick up'", () => expect(normalize("Pick-up!  DEPARTED.")).toBe("pickup departed"));
  it("reads spoken numbers", () => {
    expect(numberSpans("double zero eight six")).toEqual(["0086"]);
    expect(numberSpans("twenty six")).toEqual(["26"]);
    expect(numberSpans("job one eighty six")).toEqual(["186"]);
    expect(numberSpans("triple five")).toEqual(["555"]);
    expect(numberSpans("oh")).toEqual([]);
  });
  it("reads spelled codes", () => expect(spelledCodes("e seven nine two c six")[0]).toBe("E792C6"));
});

describe("milestones (current job J1)", () => {
  const cases: Array<[string, string]> = [
    ["departed pickup", "departed"], ["I have departed from the pickup", "departed"], ["Departed pickup!", "departed"], ["DEPARTED PICKUP", "departed"],
    ["on the way", "departed"], ["Reached port gate", "gate_in"], ["we are at the gate", "gate_in"], ["delivered", "delivered"], ["delivery done", "delivered"],
    ["cargo loaded", "loaded"], ["loading complete", "loaded"], ["reached pick up", "arrived_pickup"], ["reach the pickup", "arrived_pickup"],
    ["okay delivered", "delivered"], ["yes departed pickup", "departed"],
    ["load ho gaya", "loaded"], ["nikal gaya", "departed"], ["deliver ho gaya", "delivered"], ["gate par pahunch gaya", "gate_in"], ["pickup par pahunch gaya", "arrived_pickup"],
    ["reached destination", "arrived_consignee"], ["arrived at destination", "arrived_consignee"],
  ];
  it.each(cases)("%s -> %s", (u, stage) => {
    const r = mk(std, J1.ref).s.handle(u);
    expect(r.intent).toBe("confirm_needed");
    expect(r.pending).toMatchObject({ stage, ref: J1.ref });
  });
});

describe("naming a job", () => {
  it("'job eighty six departed pickup' picks ...86 even if another is selected", () => expect(mk(std, J2.ref).s.handle("job eighty six departed pickup").pending?.ref).toBe(J1.ref));
  it("'departed pickup for job one eighty six' picks ...186", () => expect(mk(std, J1.ref).s.handle("departed pickup for job one eighty six").pending?.ref).toBe(J3.ref));
  it("full digits", () => expect(mk(std, J2.ref).s.handle("job two zero two six zero zero zero zero eight six delivered").pending?.ref).toBe(J1.ref));
  it("'job 87 loaded'", () => expect(mk(std, J1.ref).s.handle("job 87 loaded").pending?.ref).toBe(J2.ref));
  it("spelled reference", () => expect(mk(std, J2.ref).s.handle("job e seven nine two c six reached pickup").pending?.ref).toBe(J1.ref));
  it("an unknown job is refused, never replaced by the selected job", () => {
    const r = mk(std, J1.ref).s.handle("job 999 departed pickup");
    expect(r.intent).toBe("unknown_job");
    expect(r.pending).toBeNull();
    expect(r.execute).toBeNull();
  });
  it("an ambiguous number asks which one, then 'second' picks B", () => {
    const { s } = mk([A, B], A.ref);
    const r1 = s.handle("job eighty six departed pickup");
    expect(r1.intent).toBe("choose_job");
    expect(r1.choices).toHaveLength(2);
    const r2 = s.handle("second");
    expect(r2.pending).toMatchObject({ ref: B.ref, stage: "departed" });
  });
});

describe("confirmation flow", () => {
  const exec = (u: string, c: string) => { const { s } = mk(std, J1.ref); s.handle(u); return s.handle(c); };
  it("confirm executes", () => expect(exec("departed pickup", "confirm").execute).toMatchObject({ ref: J1.ref, stage: "departed" }));
  it("'yes' executes", () => expect(exec("departed pickup", "yes").intent).toBe("execute"));
  it("'haan' executes", () => expect(exec("delivered", "haan").execute?.stage).toBe("delivered"));
  it("cancel discards, then confirm has nothing to do", () => {
    const { s } = mk(std, J1.ref);
    s.handle("departed pickup");
    expect(s.handle("cancel").intent).toBe("cancel");
    const r = s.handle("confirm");
    expect(r.intent).toBe("nothing_to_confirm");
    expect(r.execute).toBeNull();
  });
  it("'nahi' cancels", () => expect(exec("delivered", "nahi").intent).toBe("cancel"));
  it("a new step replaces the pending one", () => {
    const { s } = mk(std, J1.ref);
    s.handle("departed pickup");
    expect(s.handle("delivered").pending?.stage).toBe("delivered");
    expect(s.handle("confirm").execute?.stage).toBe("delivered");
  });
  it("confirm with nothing pending does nothing", () => expect(mk(std, J1.ref).s.handle("confirm").execute).toBeNull());
});

describe("safety", () => {
  const r = (u: string, jobs = std, cur = J1.ref): VoiceReply => mk(jobs, cur).s.handle(u);
  it("negation is refused", () => { const x = r("not delivered yet"); expect(x.intent).toBe("negated"); expect(x.pending).toBeNull(); expect(x.execute).toBeNull(); });
  it("two steps in one sentence are refused", () => { const x = r("loaded and departed"); expect(x.intent).toBe("multiple"); expect(x.pending).toBeNull(); });
  it("gibberish is not guessed", () => { const x = r("banana phone"); expect(x.intent).toBe("unknown"); expect(x.execute).toBeNull(); });
  it("empty input", () => expect(r("").intent).toBe("empty"));
  it("no active jobs", () => expect(r("departed pickup", [], "").intent).toBe("no_jobs"));
  it("several jobs and none selected asks which", () => expect(r("departed pickup", std, "").intent).toBe("which_job"));
  it("a single active job is used when none is selected", () => expect(r("departed pickup", [J2], "").pending?.ref).toBe(J2.ref));
  it("status question", () => expect(r("what is the status").say).toContain("JOB-2026-000086"));
  it("help", () => expect(r("help").intent).toBe("help"));
  it("reads the job back, speaking the last digits", () => {
    const x = r("departed pickup");
    expect(x.speak).toContain("job ending 0 0 8 6");
    expect(x.say).toContain("JOB-2026-000086");
  });
  it("refuses a step the person may not record, without queuing it", () => {
    const { s } = mk(std, J1.ref, { t: 1 }, ((st: string) => st !== "gate_in") as never);
    const x = s.handle("reached port gate");
    expect(x.intent).toBe("not_allowed");
    expect(x.pending).toBeNull();
    expect(s.handle("confirm").execute).toBeNull();
  });
});

describe("time rules", () => {
  it("a pending confirmation expires after 30 seconds", () => {
    const { s, clock } = mk(std, J1.ref, { t: 5_000_000 });
    s.handle("departed pickup");
    clock.t += 31_000;
    const r = s.handle("confirm");
    expect(r.intent).toBe("nothing_to_confirm");
    expect(r.execute).toBeNull();
  });
  it("the same step for the same job within 60 seconds is blocked, then allowed again", () => {
    const { s, clock } = mk(std, J1.ref, { t: 9_000_000 });
    s.handle("departed pickup"); const first = s.handle("confirm");
    clock.t += 10_000;
    s.handle("departed pickup"); const second = s.handle("confirm");
    clock.t += 61_000;
    s.handle("departed pickup"); const third = s.handle("confirm");
    expect(first.intent).toBe("execute");
    expect(second.intent).toBe("duplicate");
    expect(second.execute).toBeNull();
    expect(third.intent).toBe("execute");
  });
  it("undoLast allows an immediate retry after a failed send", () => {
    const { s } = mk(std, J1.ref);
    s.handle("departed pickup"); expect(s.handle("confirm").intent).toBe("execute");
    s.undoLast();
    s.handle("departed pickup"); expect(s.handle("confirm").intent).toBe("execute");
  });
});
