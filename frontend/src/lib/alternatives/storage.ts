/**
 * 비교 계획을 이 브라우저에 둔다. `localStorage`에 계획마다 열쇠 하나, 지금 보는 계획의 번호는 `sessionStorage`에.
 * 읽지 못한 계획은 지우지 않고 원래 글 그대로 남겨 둔다(화면에서 파일로 받거나 지운다).
 */
import { browserStorage } from "@/lib/zone/storage";
import { readDocument, writeDocument } from "./document";
import type { Plan } from "./model";

export const PLAN_KEY_PREFIX = "chigis.plan.v1.";
export const CURRENT_PLAN_KEY = "chigis.plan.current";

export type PlanStorage = Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length">;
export type SessionStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export interface UnreadablePlan {
  key: string;
  raw: string;
}

export interface LoadedPlans {
  /** 만든 때의 순서 */
  plans: Plan[];
  unreadable: UnreadablePlan[];
  /** 저장소를 읽을 수 있는지(차단되어 있으면 false) */
  available: boolean;
}

export const planKey = (id: string) => `${PLAN_KEY_PREFIX}${id}`;

export function planStorage(): PlanStorage | null {
  return browserStorage();
}

/** 저장소가 막혀 있으면 접근하는 것만으로 예외를 낸다. */
export function sessionStore(): SessionStorage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

/** 열쇠에 든 글을 계획으로 읽는다. 계획의 번호는 열쇠의 것을 쓴다(다시 저장할 곳이 같아야 한다). */
export function parseStored(key: string, raw: string): Plan | null {
  const read = readDocument(raw);
  return read.ok ? { ...read.plan, id: key.slice(PLAN_KEY_PREFIX.length) } : null;
}

const byCreation = (a: Plan, b: Plan) => a.createdAt.localeCompare(b.createdAt) || a.id.localeCompare(b.id);

export function sortPlans(plans: readonly Plan[]): Plan[] {
  return [...plans].sort(byCreation);
}

export function loadPlans(storage: PlanStorage | null): LoadedPlans {
  const none = { plans: [], unreadable: [], available: false };
  if (storage === null) return none;
  const entries: UnreadablePlan[] = [];
  try {
    for (let index = 0; index < storage.length; index += 1) {
      const key = storage.key(index);
      if (key === null || !key.startsWith(PLAN_KEY_PREFIX)) continue;
      const raw = storage.getItem(key);
      if (raw !== null) entries.push({ key, raw });
    }
  } catch {
    return none;
  }
  const plans: Plan[] = [];
  const unreadable: UnreadablePlan[] = [];
  for (const entry of entries) {
    const plan = parseStored(entry.key, entry.raw);
    if (plan === null) unreadable.push(entry);
    else plans.push(plan);
  }
  unreadable.sort((a, b) => a.key.localeCompare(b.key));
  return { plans: sortPlans(plans), unreadable, available: true };
}

/** 저장하지 못하면(차단, 용량) false */
export function savePlan(storage: PlanStorage | null, plan: Plan): boolean {
  if (storage === null) return false;
  try {
    storage.setItem(planKey(plan.id), writeDocument(plan));
    return true;
  } catch {
    return false;
  }
}

export function removeKey(storage: PlanStorage | null, key: string): boolean {
  if (storage === null) return false;
  try {
    storage.removeItem(key);
    return true;
  } catch {
    return false;
  }
}

export function readCurrentPlanId(storage: SessionStorage | null): string | null {
  try {
    return storage?.getItem(CURRENT_PLAN_KEY) ?? null;
  } catch {
    return null;
  }
}

/** 탭마다 보던 계획. 적지 못해도 계획 자체에는 영향이 없어 넘어간다. */
export function writeCurrentPlanId(storage: SessionStorage | null, id: string | null): void {
  try {
    if (id === null) storage?.removeItem(CURRENT_PLAN_KEY);
    else storage?.setItem(CURRENT_PLAN_KEY, id);
  } catch {
    // 막혀 있으면 새로 고칠 때 가장 최근에 고친 계획을 연다.
  }
}
