/**
 * 비교 계획의 상태. 고칠 때마다 그 계획만 저장한다. 분석은 지금 값이 아닌 대안만 하나씩 차례로 보낸다.
 * 구역의 좌표와 이름은 콘솔에 남기지 않는다.
 */
import { create } from "zustand";
import { analyzeAlternative } from "@/lib/api/alternatives";
import { ApiError, isAbortError, type ApiErrorKind } from "@/lib/api/errors";
import { apiMessages } from "@/lib/api/messages";
import { currentLanguage } from "@/lib/i18n/language";
import { zoneMessages } from "@/lib/zone/messages";
import { digestOf } from "./digest";
import { buildAlternative, needsAnalysis } from "./input";
import { MAX_PLANS, type Plan } from "./model";
import { updateAlternative } from "./operations";
import {
  loadPlans,
  parseStored,
  PLAN_KEY_PREFIX,
  planKey,
  planStorage,
  readCurrentPlanId,
  removeKey,
  savePlan,
  sessionStore,
  sortPlans,
  writeCurrentPlanId,
  type UnreadablePlan,
} from "./storage";

export interface AlternativeFailure {
  /** 서버가 가리킨 구역. 대안 전체의 오류면 null */
  zoneId: string | null;
  kind: ApiErrorKind | "unknown";
  /** 서버가 준 문장. 우리의 통신 오류 문장이면 null이고 보일 때 지금 언어로 고른다. */
  message: string | null;
  /** 도형 오류의 까닭(서버의 `details.reason`) */
  reason: string | null;
}

export interface RunState {
  planId: string;
  total: number;
  /** 지금 보내는 것이 몇 번째인지(1부터) */
  index: number;
}

/**
 * 끝난 분석의 결과. 다른 계획을 보고 있으면 화면은 알리지 않고, 그 계획으로 돌아오면 다시 보인다(멈춘 까닭과
 * "다시 시도"가 남는다). 마침·그만둠은 그 계획을 고치면 지운다.
 */
export type RunOutcome = { planId: string } & (
  | { kind: "done"; rejected: number }
  | { kind: "stopped" }
  | { kind: "halted"; failure: AlternativeFailure }
);

interface AlternativeState {
  loaded: boolean;
  /** 저장소를 읽을 수 있는지 */
  available: boolean;
  plans: Plan[];
  unreadable: UnreadablePlan[];
  currentId: string | null;
  /** 저장하지 못한 계획 */
  unsaved: readonly string[];
  viewingVersionId: string | null;
  run: RunState | null;
  outcome: RunOutcome | null;
  /** 대안마다 분석이 거절된 까닭 */
  failures: Readonly<Record<string, AlternativeFailure>>;

  load(): void;
  select(planId: string): void;
  /** 열 개가 차 있으면 더하지 않고 false */
  addPlan(plan: Plan): boolean;
  updatePlan(planId: string, change: (plan: Plan) => Plan): void;
  removePlan(planId: string): void;
  removeUnreadable(key: string): void;
  view(versionId: string | null): void;
  analyze(analysisId: string, onAnalysisChanged: () => void): Promise<void>;
  stop(): void;
}

const INITIAL = {
  loaded: false,
  available: true,
  plans: [],
  unreadable: [],
  currentId: null,
  unsaved: [],
  viewingVersionId: null,
  run: null,
  outcome: null,
  failures: {},
} satisfies Partial<AlternativeState>;

/** 저장해 둔 것이 없으면 가장 최근에 고친 계획을 연다. */
function pickCurrent(plans: readonly Plan[], wanted: string | null): string | null {
  if (wanted !== null && plans.some((plan) => plan.id === wanted)) return wanted;
  const latest = [...plans].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))[0];
  return latest?.id ?? null;
}

/** 거절의 까닭. 서버의 문장은 보낸 언어 그대로 담는다. */
function describeFailure(error: unknown, zoneIds: readonly string[]): AlternativeFailure {
  if (!(error instanceof ApiError)) return { zoneId: null, kind: "unknown", message: null, reason: null };
  const { kind, message, details } = error;
  const record = typeof details === "object" && details !== null ? (details as Record<string, unknown>) : {};
  const index = record["zone_index"];
  return {
    zoneId: typeof index === "number" ? (zoneIds[index] ?? null) : null,
    kind,
    // 우리 문장은 담지 않는다. 담아 두면 언어를 바꿔도 앞의 언어가 남는다.
    message: message === apiMessages[kind] ? null : message,
    reason: typeof record["reason"] === "string" ? record["reason"] : null,
  };
}

/** 실패를 지금 언어의 문장으로 */
export function failureSentence(failure: AlternativeFailure): string {
  if (failure.kind === "unknown") return zoneMessages.failure.unknown;
  return failure.message ?? apiMessages[failure.kind];
}

/** 이 대안만의 문제라 다음 대안은 보낼 수 있다. */
const ownRejection = (error: unknown) =>
  error instanceof ApiError && (error.status === 422 || error.status === 413);

let controller: AbortController | null = null;
let listening = false;

export const useAlternativeStore = create<AlternativeState>()((set, get) => {
  const storage = () => planStorage();

  const setCurrent = (currentId: string | null) => {
    set({ currentId, viewingVersionId: null });
    writeCurrentPlanId(sessionStore(), currentId);
  };

  const persist = (plan: Plan) => {
    const saved = savePlan(storage(), plan);
    set(({ unsaved }) => {
      const others = unsaved.filter((id) => id !== plan.id);
      return { unsaved: saved ? others : [...others, plan.id] };
    });
  };

  /** 다른 탭에서 바꾼 계획을 다시 읽는다. */
  const reread = (key: string, raw: string | null) => {
    const id = key.slice(PLAN_KEY_PREFIX.length);
    const plan = raw === null ? null : parseStored(key, raw);
    set(({ plans, unreadable }) => {
      const others = plans.filter((item) => item.id !== id);
      const broken = unreadable.filter((item) => item.key !== key);
      return {
        plans: plan ? sortPlans([...others, plan]) : others,
        unreadable: raw !== null && plan === null ? [...broken, { key, raw }] : broken,
      };
    });
    const { plans, currentId } = get();
    if (!plans.some((item) => item.id === currentId)) setCurrent(pickCurrent(plans, null));
  };

  const readAll = () => {
    const { plans, unreadable, available } = loadPlans(storage());
    set({ plans, unreadable, available });
    const wanted = get().currentId ?? readCurrentPlanId(sessionStore());
    const currentId = pickCurrent(plans, wanted);
    set({ currentId });
    writeCurrentPlanId(sessionStore(), currentId);
  };

  const listen = () => {
    if (listening) return;
    listening = true;
    window.addEventListener("storage", (event) => {
      if (!get().loaded) return;
      if (event.key === null) readAll();
      else if (event.key.startsWith(PLAN_KEY_PREFIX)) reread(event.key, event.newValue);
    });
  };

  return {
    ...INITIAL,

    load: () => {
      if (get().loaded) return;
      listen();
      readAll();
      set({ loaded: true });
    },

    select: (planId) => {
      if (get().plans.some((plan) => plan.id === planId)) setCurrent(planId);
    },

    addPlan: (plan) => {
      if (get().plans.length >= MAX_PLANS) return false;
      set(({ plans }) => ({ plans: sortPlans([...plans, plan]) }));
      setCurrent(plan.id);
      persist(plan);
      return true;
    },

    updatePlan: (planId, change) => {
      const plan = get().plans.find((item) => item.id === planId);
      if (!plan) return;
      const changed = change(plan);
      if (changed === plan) return;
      const next = { ...changed, updatedAt: new Date().toISOString() };
      // 고친 대안의 옛 거절 까닭은 지운다.
      const before = new Map(plan.alternatives.map((item) => [item.id, item]));
      const after = new Map(next.alternatives.map((item) => [item.id, item]));
      set(({ plans, failures, outcome }) => ({
        plans: plans.map((item) => (item.id === planId ? next : item)),
        failures: Object.fromEntries(
          Object.entries(failures).filter(([id]) => !before.has(id) || before.get(id) === after.get(id)),
        ),
        // 고친 계획의 "마쳤습니다"와 "그만두었습니다"는 더는 맞지 않는다.
        outcome: outcome?.planId === planId && outcome.kind !== "halted" ? null : outcome,
      }));
      persist(next);
    },

    removePlan: (planId) => {
      if (get().run?.planId === planId) get().stop();
      removeKey(storage(), planKey(planId));
      set(({ plans, unsaved, outcome }) => ({
        plans: plans.filter((plan) => plan.id !== planId),
        unsaved: unsaved.filter((id) => id !== planId),
        outcome: outcome?.planId === planId ? null : outcome,
      }));
      if (get().currentId === planId) setCurrent(pickCurrent(get().plans, null));
    },

    removeUnreadable: (key) => {
      removeKey(storage(), key);
      set(({ unreadable }) => ({ unreadable: unreadable.filter((item) => item.key !== key) }));
    },

    view: (viewingVersionId) => set({ viewingVersionId }),

    analyze: async (analysisId, onAnalysisChanged) => {
      const planId = get().currentId;
      const plan = get().plans.find((item) => item.id === planId);
      if (!plan || get().run) return;
      const queue = plan.alternatives.filter((item) => needsAnalysis(item, analysisId)).map((item) => item.id);
      if (queue.length === 0) return;

      const own = new AbortController();
      controller = own;
      set(({ failures }) => ({
        run: { planId: plan.id, total: queue.length, index: 0 },
        outcome: null,
        failures: Object.fromEntries(Object.entries(failures).filter(([id]) => !queue.includes(id))),
      }));

      let rejected = 0;
      for (const [position, id] of queue.entries()) {
        const alternative = get()
          .plans.find((item) => item.id === plan.id)
          ?.alternatives.find((item) => item.id === id);
        // 그사이 지웠거나 입력을 만들 수 없게 고친 대안은 보내지 않는다.
        const built = alternative && buildAlternative(alternative);
        if (!alternative || !built?.ok) continue;
        set({ run: { planId: plan.id, total: queue.length, index: position + 1 } });
        const language = currentLanguage();
        const zoneIds = alternative.zones.map((zone) => zone.id);
        try {
          const response = await analyzeAlternative(built.request, { signal: own.signal });
          if (own.signal.aborted) break;
          const result = { input: built.input, digest: digestOf(response, language) };
          // 지운 대안이면 아무것도 바뀌지 않는다.
          get().updatePlan(plan.id, (current) => updateAlternative(current, id, (item) => ({ ...item, result })));
          if (response.analysis.analysis_id !== analysisId) onAnalysisChanged();
        } catch (error) {
          if (own.signal.aborted || isAbortError(error)) break;
          const failure = describeFailure(error, zoneIds);
          if (!ownRejection(error)) {
            controller = null;
            set({ run: null, outcome: { planId: plan.id, kind: "halted", failure } });
            return;
          }
          rejected += 1;
          set(({ failures }) => ({ failures: { ...failures, [id]: failure } }));
        }
      }
      // 그만두었으면 `stop`이 이미 알렸다. 그 뒤에 새로 시작한 것이 있어도 건드리지 않는다.
      if (controller !== own) return;
      controller = null;
      set({ run: null, outcome: { planId: plan.id, kind: "done", rejected } });
    },

    stop: () => {
      const { run } = get();
      if (!controller || !run) return;
      controller.abort();
      controller = null;
      set({ run: null, outcome: { planId: run.planId, kind: "stopped" } });
    },
  };
});

/** 시험에서 처음 상태로 되돌린다. `storage` 이벤트 듣기는 한 번만 붙인 것을 그대로 쓴다. */
export function resetAlternativeStore(): void {
  controller?.abort();
  controller = null;
  useAlternativeStore.setState({ ...INITIAL, plans: [], unreadable: [], unsaved: [], failures: {} });
}
