import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AlternativeRequest } from "@/lib/api";
import { setLanguage } from "@/lib/i18n/language";
import { makeAlternativeAnalysis } from "@/test-utils/api-fixtures";
import { jsonResponse } from "@/test-utils/fetch";
import { writeDocument } from "./document";
import { MAX_PLANS, type Plan } from "./model";
import { updateAlternative } from "./operations";
import { planKey } from "./storage";
import { failureSentence, resetAlternativeStore, useAlternativeStore } from "./store";
import { alternative, analyzed, plan } from "./testing";

const ANALYSIS = "R1-0000000000";
const store = () => useAlternativeStore.getState();
const current = (): Plan => store().plans.find((item) => item.id === store().currentId)!;
const noop = () => undefined;

type Answer = (request: AlternativeRequest) => Response | Promise<Response>;

/** 보낸 요청을 모으고 `answer`로 답하는 가짜 서버. 끊으면 요청이 `AbortError`로 끝난다. */
function serve(answer: Answer) {
  const sent: AlternativeRequest[] = [];
  const signals: AbortSignal[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((_url: string, init: RequestInit) => {
      const body = JSON.parse(init.body as string) as AlternativeRequest;
      sent.push(body);
      signals.push(init.signal!);
      return new Promise<Response>((resolve, reject) => {
        init.signal!.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        void Promise.resolve(answer(body)).then(resolve, reject);
      });
    }),
  );
  return { sent, signals };
}

const ok = (request: AlternativeRequest) =>
  jsonResponse(
    makeAlternativeAnalysis({}, { name: request.name, zoneNames: request.zones.map((zone) => zone.name) }),
  );

/** 시험이 부를 때까지 답하지 않는 서버 */
function held() {
  const pending: (() => void)[] = [];
  const server = serve((request) => new Promise<Response>((resolve) => pending.push(() => resolve(ok(request)))));
  return { ...server, release: () => pending.shift()!() };
}

const refuse = (status: number, code: string, message: string, details: unknown = null) =>
  jsonResponse({ error: { code, message, details } }, { status });

const three = () =>
  plan({ alternatives: [alternative("A"), analyzed(alternative("B")), alternative("C")], id: "p-1" });

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  resetAlternativeStore();
  store().load();
  store().addPlan(three());
});

describe("분석", () => {
  it("지금 값이 아닌 대안만 차례로 하나씩 보내고 결과를 담아 저장한다", async () => {
    const { sent, release } = held();
    const done = store().analyze(ANALYSIS, noop);
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    expect(store().run).toEqual({ planId: "p-1", total: 2, index: 1 });
    release();
    await vi.waitFor(() => expect(sent).toHaveLength(2));
    expect(store().run).toEqual({ planId: "p-1", total: 2, index: 2 });
    release();
    await done;

    expect(sent.map((request) => request.name)).toEqual(["대안 A", "대안 C"]);
    expect(store().run).toBeNull();
    expect(store().outcome).toMatchObject({ kind: "done", rejected: 0 });
    expect(current().alternatives.every((item) => item.result !== null)).toBe(true);
    expect(localStorage.getItem(planKey("p-1"))).toContain("R1-0000000000");
  });

  it("422는 그 대안에 까닭을 적고 다음으로 간다. 구역 번호가 없으면 대안 전체의 것이다", async () => {
    serve((request) =>
      request.name === "대안 A"
        ? refuse(422, "invalid_geometry", "시험용: 모양이 틀렸습니다.", { zone_index: 1, reason: "시험용: 교차" })
        : refuse(422, "alternative_too_complex", "시험용: 너무 잘게 겹쳐 있습니다."),
    );
    await store().analyze(ANALYSIS, noop);

    expect(store().outcome).toMatchObject({ kind: "done", rejected: 2 });
    expect(store().failures["A"]).toEqual({
      zoneId: "z-2",
      kind: "server",
      message: "시험용: 모양이 틀렸습니다.",
      reason: "시험용: 교차",
    });
    expect(store().failures["C"]).toEqual({
      zoneId: null,
      kind: "server",
      message: "시험용: 너무 잘게 겹쳐 있습니다.",
      reason: null,
    });
    // 대안을 고치면 그 대안의 옛 까닭은 지운다.
    store().updatePlan("p-1", (value) => updateAlternative(value, "A", (item) => ({ ...item, buffer: "600" })));
    expect(Object.keys(store().failures)).toEqual(["C"]);
  });

  it.each([
    ["429", () => refuse(429, "too_many_requests", "시험용: 다른 분석을 처리하고 있습니다.")],
    ["503", () => refuse(503, "data_not_ready", "시험용: 자료가 없습니다.")],
    ["500", () => jsonResponse({}, { status: 500 })],
    ["연결 실패", () => Promise.reject(new TypeError("fetch failed"))],
  ] as const)("%s면 거기서 멈춘다", async (_, answer) => {
    const { sent } = serve(answer);
    await store().analyze(ANALYSIS, noop);
    expect(sent).toHaveLength(1);
    expect(store().run).toBeNull();
    expect(store().outcome?.kind).toBe("halted");
    expect(store().failures).toEqual({});
  });

  it("우리의 통신 오류 문장은 담지 않고 보일 때 지금 언어로 고른다", async () => {
    serve(() => Promise.reject(new TypeError("fetch failed")));
    await store().analyze(ANALYSIS, noop);
    const outcome = store().outcome;
    if (outcome?.kind !== "halted") throw new Error("멈추지 않았습니다.");
    expect(outcome.failure.message).toBeNull();
    setLanguage("en");
    expect(failureSentence(outcome.failure)).toBe(
      "Could not reach the server. Check that the server is running, then try again.",
    );
  });

  it("그만두면 보내던 요청을 끊고 남은 것은 보내지 않는다", async () => {
    const { sent, signals } = serve(() => new Promise<Response>(() => undefined));
    const done = store().analyze(ANALYSIS, noop);
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    store().stop();
    await done;
    expect(signals[0]!.aborted).toBe(true);
    expect(sent).toHaveLength(1);
    expect(store().run).toBeNull();
    expect(store().outcome).toMatchObject({ kind: "stopped" });
    expect(current().alternatives[0]!.result).toBeNull();
  });

  it("보내는 동안 지운 대안은 보내지 않고, 고친 대안은 보낸 값과 함께 담는다", async () => {
    const { sent, release } = held();
    const done = store().analyze(ANALYSIS, noop);
    await vi.waitFor(() => expect(sent).toHaveLength(1));
    // 보내는 중인 A를 고치고, 기다리는 C를 지운다.
    store().updatePlan("p-1", (value) => {
      const edited = updateAlternative(value, "A", (item) => ({ ...item, buffer: "700" }));
      return { ...edited, alternatives: edited.alternatives.filter((item) => item.id !== "C") };
    });
    release();
    await done;

    expect(sent).toHaveLength(1);
    const [a] = current().alternatives;
    expect(a!.buffer).toBe("700");
    expect(a!.result!.input.buffer_m).toBe(500);
    expect(current().alternatives.map((item) => item.id)).toEqual(["A", "B"]);
  });

  it("응답의 분석 ID가 다르면 분석 정보를 다시 받게 알린다", async () => {
    serve(ok);
    const changed = vi.fn();
    // B도 지금 분석의 값이 아니라 셋 다 보낸다.
    await store().analyze("R1-old0000000", changed);
    expect(changed).toHaveBeenCalledTimes(3);
  });

  it("보낸 언어를 요약에 적는다", async () => {
    serve(ok);
    setLanguage("en");
    await store().analyze(ANALYSIS, noop);
    expect(current().alternatives[0]!.result!.digest.language).toBe("en");
  });
});

describe("계획", () => {
  it("열 개까지 두고, 지우면 가장 최근에 고친 것을 연다", () => {
    for (let index = 2; index <= MAX_PLANS; index += 1) {
      expect(store().addPlan(plan({ id: `p-${index}`, updatedAt: `2026-12-31T0${index % 10}:00:00Z` }))).toBe(true);
    }
    expect(store().addPlan(plan({ id: "p-more" }))).toBe(false);
    expect(store().currentId).toBe(`p-${MAX_PLANS}`);
    expect(sessionStorage.getItem("chigis.plan.current")).toBe(`p-${MAX_PLANS}`);
    store().removePlan(`p-${MAX_PLANS}`);
    expect(store().currentId).toBe("p-9");
    expect(localStorage.getItem(planKey(`p-${MAX_PLANS}`))).toBeNull();
  });

  it("다시 열면 보던 계획을, 보던 것이 없으면 가장 최근에 고친 것을 연다", () => {
    store().addPlan(plan({ id: "p-2", updatedAt: "2030-01-01T00:00:00Z" }));
    store().select("p-1");
    resetAlternativeStore();
    store().load();
    expect(store().currentId).toBe("p-1");
    resetAlternativeStore();
    sessionStorage.clear();
    store().load();
    expect(store().currentId).toBe("p-2");
  });

  it("다른 탭에서 바꾼 계획을 다시 읽고, 읽지 못하게 바뀌면 남겨 둔다", () => {
    const key = planKey("p-1");
    const changed = writeDocument({ ...current(), name: "다른 탭에서 바꿈" });
    localStorage.setItem(key, changed);
    window.dispatchEvent(new StorageEvent("storage", { key, newValue: changed }));
    expect(current().name).toBe("다른 탭에서 바꿈");

    window.dispatchEvent(new StorageEvent("storage", { key, newValue: "{깨짐" }));
    expect(store().plans).toEqual([]);
    expect(store().unreadable).toEqual([{ key, raw: "{깨짐" }]);
    expect(store().currentId).toBeNull();

    window.dispatchEvent(new StorageEvent("storage", { key, newValue: null }));
    expect(store().unreadable).toEqual([]);
  });

  it("저장하지 못하면 알리고 화면에는 남긴다", () => {
    const failing = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    store().updatePlan("p-1", (value) => ({ ...value, name: "새 이름" }));
    expect(current().name).toBe("새 이름");
    expect(store().unsaved).toEqual(["p-1"]);
    failing.mockRestore();
    store().updatePlan("p-1", (value) => ({ ...value, name: "다시" }));
    expect(store().unsaved).toEqual([]);
  });
});
