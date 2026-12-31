import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  CURRENT_PLAN_KEY,
  loadPlans,
  PLAN_KEY_PREFIX,
  planKey,
  planStorage,
  readCurrentPlanId,
  removeKey,
  savePlan,
  sessionStore,
  writeCurrentPlanId,
  type PlanStorage,
  type SessionStorage,
} from "./storage";
import { alternative, analyzed, plan } from "./testing";

const blocked: PlanStorage & SessionStorage = {
  get length(): number {
    throw new Error("blocked");
  },
  key: () => {
    throw new Error("blocked");
  },
  getItem: () => {
    throw new Error("blocked");
  },
  setItem: () => {
    throw new Error("QuotaExceededError");
  },
  removeItem: () => {
    throw new Error("blocked");
  },
};

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});
afterEach(() => localStorage.clear());

describe("계획의 저장", () => {
  it("계획마다 열쇠 하나에 저장하고 만든 때의 순서로 읽는다", () => {
    const late = plan({ id: "p-late", createdAt: "2026-12-31T02:00:00.000Z" });
    const early = plan({ id: "p-early", createdAt: "2026-12-31T01:00:00.000Z", alternatives: [analyzed(alternative("A"))] });
    expect(savePlan(planStorage(), late)).toBe(true);
    expect(savePlan(planStorage(), early)).toBe(true);
    localStorage.setItem("chigis.zones.v1", "다른 것");

    expect(Object.keys(localStorage).sort()).toEqual(["chigis.plan.v1.p-early", "chigis.plan.v1.p-late", "chigis.zones.v1"]);
    expect(planKey("x")).toBe(`${PLAN_KEY_PREFIX}x`);
    const loaded = loadPlans(planStorage());
    expect(loaded).toEqual({ plans: [early, late], unreadable: [], available: true });
  });

  it("읽지 못한 것은 원래 글 그대로 두고, 읽는 것만으로는 지우지 않는다", () => {
    const newer = JSON.stringify({ format: "chigis.plan", version: 9, plan: {}, shapes: [] });
    localStorage.setItem(planKey("b"), newer);
    localStorage.setItem(planKey("a"), "{깨진 글");
    savePlan(planStorage(), plan({ id: "good" }));

    const loaded = loadPlans(planStorage());
    expect(loaded.plans.map((item) => item.id)).toEqual(["good"]);
    expect(loaded.unreadable).toEqual([
      { key: planKey("a"), raw: "{깨진 글" },
      { key: planKey("b"), raw: newer },
    ]);
    expect(localStorage.getItem(planKey("a"))).toBe("{깨진 글");

    expect(removeKey(planStorage(), planKey("a"))).toBe(true);
    expect(loadPlans(planStorage()).unreadable).toHaveLength(1);
  });

  it("계획의 번호는 열쇠의 것을 쓴다", () => {
    savePlan(planStorage(), plan({ id: "원래" }));
    localStorage.setItem(planKey("옮김"), localStorage.getItem(planKey("원래"))!);
    localStorage.removeItem(planKey("원래"));
    expect(loadPlans(planStorage()).plans.map((item) => item.id)).toEqual(["옮김"]);
  });

  it("저장소가 막혀 있으면 알리고 예외를 내지 않는다", () => {
    expect(loadPlans(null)).toEqual({ plans: [], unreadable: [], available: false });
    expect(loadPlans(blocked)).toEqual({ plans: [], unreadable: [], available: false });
    expect(savePlan(null, plan())).toBe(false);
    expect(savePlan(blocked, plan())).toBe(false);
    expect(removeKey(blocked, "x")).toBe(false);
    expect(readCurrentPlanId(blocked)).toBeNull();
    expect(() => writeCurrentPlanId(blocked, "p")).not.toThrow();
  });

  it("지금 보는 계획의 번호는 sessionStorage에 둔다", () => {
    writeCurrentPlanId(sessionStore(), "p-1");
    expect(sessionStorage.getItem(CURRENT_PLAN_KEY)).toBe("p-1");
    expect(localStorage.getItem(CURRENT_PLAN_KEY)).toBeNull();
    expect(readCurrentPlanId(sessionStore())).toBe("p-1");
    writeCurrentPlanId(sessionStore(), null);
    expect(readCurrentPlanId(sessionStore())).toBeNull();
  });
});
