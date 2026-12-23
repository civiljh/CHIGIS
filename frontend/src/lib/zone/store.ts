/**
 * 개발 구역의 상태. 패널이 닫히거나 바뀌어도 입력값과 결과가 남도록 여기에 둔다.
 * 구역과 조건만 브라우저에 저장하고, 분석 결과는 메모리에만 둔다.
 */
import { create } from "zustand";
import {
  ApiError,
  analyzeZone,
  isAbortError,
  type ApiErrorKind,
  type PolygonGeometry,
  type ZoneAnalysis,
  type ZoneRequest,
} from "@/lib/api";
import { emptyConditionForm, type ConditionField, type ConditionForm } from "./conditions";
import { emptyCoordinateForm, type CoordinateField, type CoordinateForm } from "./coordinates";
import { zoneMessages } from "./messages.ko";
import { MAX_ZONES, isValidName, newZoneId, nextZoneName, type ZoneRecord } from "./record";
import { buildZoneRequest } from "./request";
import { browserStorage, loadZones, saveZones, type ZoneStorage } from "./storage";

export interface ZoneResult {
  /** 실제로 보낸 요청. 지금 값과 비교해 결과가 오래됐는지 판단한다. */
  request: ZoneRequest;
  analysis: ZoneAnalysis;
}

/** 파일에서 가져온 구역처럼 여러 개를 한 번에 더할 때의 하나 */
export interface NewZone {
  /** null이면 자동 이름을 붙인다. */
  name: string | null;
  geometry: PolygonGeometry;
  /** null이면 빈 조건 */
  form: ConditionForm | null;
}

export interface ZoneFailure {
  kind: ApiErrorKind | "unknown";
  /** 서버가 준 문장이나 통신 오류 문장 */
  message: string;
  /** 도형 오류의 이유(서버의 `details.reason`) */
  reason: string | null;
  /** 요청 내용 때문에 거절된 것(4xx)은 다시 보내도 같다. */
  retryable: boolean;
}

export interface ZoneState {
  zones: readonly ZoneRecord[];
  selectedId: string | null;
  results: Readonly<Record<string, ZoneResult>>;
  failures: Readonly<Record<string, ZoneFailure>>;
  /** 분석을 눌러 본 구역은 입력 오류를 모두 보인다. */
  revealed: Readonly<Record<string, boolean>>;
  /** 분석 요청을 보낸 구역. 요청은 한 번에 하나다. */
  pendingId: string | null;
  coordinates: CoordinateForm;
  coordinatesOpen: boolean;
  renaming: { id: string; draft: string } | null;
  /** 저장해 둔 것을 읽었는지 */
  loaded: boolean;
  /** 읽지 못해 버린 것이 있음 */
  storageLost: boolean;
  /** 이 브라우저에 저장하지 못함(차단, 용량) */
  storageFailed: boolean;
}

export interface ZoneActions {
  /** 저장해 둔 구역을 한 번만 읽는다. 화면이 붙은 뒤에 부른다. */
  load: (storage?: ZoneStorage | null) => void;
  /** 새 구역을 만들고 고른다. 10개가 차 있으면 null */
  addZone: (geometry: PolygonGeometry) => string | null;
  /** 남은 자리만큼 더하고 첫 번째를 고른다. 더한 것의 ID를 준다. */
  addZones: (items: readonly NewZone[]) => string[];
  selectZone: (id: string) => void;
  startRename: (id: string) => void;
  setRenameDraft: (draft: string) => void;
  cancelRename: () => void;
  /** 1–50자가 아니면 바꾸지 않고 false */
  renameZone: (id: string, name: string) => boolean;
  removeZone: (id: string) => void;
  updateGeometry: (id: string, geometry: PolygonGeometry) => void;
  setCondition: <K extends ConditionField>(id: string, field: K, value: ConditionForm[K]) => void;
  setCoordinate: (field: CoordinateField, value: string) => void;
  setCoordinatesOpen: (open: boolean) => void;
  analyze: (id: string) => Promise<void>;
  cancelAnalysis: () => void;
  /** 시험용: 처음 상태로 되돌린다. 저장해 둔 것은 건드리지 않는다. */
  reset: () => void;
}

export function initialZoneState(): ZoneState {
  return {
    zones: [],
    selectedId: null,
    results: {},
    failures: {},
    revealed: {},
    pendingId: null,
    coordinates: emptyCoordinateForm(),
    coordinatesOpen: false,
    renaming: null,
    loaded: false,
    storageLost: false,
    storageFailed: false,
  };
}

function without<T>(record: Readonly<Record<string, T>>, key: string): Record<string, T> {
  return Object.fromEntries(Object.entries(record).filter(([name]) => name !== key));
}

function describeFailure(error: unknown): ZoneFailure {
  if (!(error instanceof ApiError)) {
    return { kind: "unknown", message: zoneMessages.failure.unknown, reason: null, retryable: true };
  }
  const { kind, message, status, details } = error;
  const reason =
    typeof details === "object" && details !== null && "reason" in details && typeof details.reason === "string"
      ? details.reason
      : null;
  return { kind, message, reason, retryable: status === null || status < 400 || status >= 500 };
}

export const useZoneStore = create<ZoneState & ZoneActions>()((set, get) => {
  let storage: ZoneStorage | null = null;
  let inFlight: AbortController | null = null;

  function persist(): void {
    set({ storageFailed: !saveZones(storage, get().zones) });
  }

  function ensureLoaded(): void {
    if (!get().loaded) get().load();
  }

  function changeZone(id: string, change: (zone: ZoneRecord) => ZoneRecord): void {
    ensureLoaded();
    set({ zones: get().zones.map((zone) => (zone.id === id ? change(zone) : zone)) });
    persist();
  }

  function cancel(): void {
    if (inFlight === null) return;
    inFlight.abort();
    inFlight = null;
    set({ pendingId: null });
  }

  function cancelFor(id: string): void {
    if (get().pendingId === id) cancel();
  }

  return {
    ...initialZoneState(),

    load: (source = browserStorage()) => {
      if (get().loaded) return;
      storage = source;
      const { zones, lost, available } = loadZones(source);
      set({ zones, selectedId: zones[0]?.id ?? null, loaded: true, storageLost: lost, storageFailed: !available });
      // 버린 것은 저장소에서도 지운다.
      if (lost) persist();
    },

    addZone: (geometry) => {
      ensureLoaded();
      const { zones } = get();
      if (zones.length >= MAX_ZONES) return null;
      const zone = { id: newZoneId(), name: nextZoneName(zones), geometry, form: emptyConditionForm() };
      cancel();
      set({ zones: [...zones, zone], selectedId: zone.id, renaming: null });
      persist();
      return zone.id;
    },

    addZones: (items) => {
      ensureLoaded();
      const { zones } = get();
      const taken = items.slice(0, Math.max(0, MAX_ZONES - zones.length));
      if (taken.length === 0) return [];
      // 자동 이름은 지금 있는 이름과 이번에 함께 들어오는 이름을 모두 피한다.
      const named: { name: string }[] = [...zones, ...taken.flatMap(({ name }) => (name === null ? [] : [{ name }]))];
      const added = taken.map(({ name, geometry, form }): ZoneRecord => {
        let label = name !== null && isValidName(name) ? name : null;
        if (label === null) {
          label = nextZoneName(named);
          named.push({ name: label });
        }
        return { id: newZoneId(), name: label, geometry, form: form ? { ...form } : emptyConditionForm() };
      });
      cancel();
      set({ zones: [...zones, ...added], selectedId: added[0]!.id, renaming: null });
      persist();
      return added.map((zone) => zone.id);
    },

    selectZone: (id) => {
      const { zones, selectedId } = get();
      if (id === selectedId || !zones.some((zone) => zone.id === id)) return;
      cancel();
      set({ selectedId: id, renaming: null });
    },

    startRename: (id) => {
      const zone = get().zones.find((item) => item.id === id);
      if (zone) set({ renaming: { id, draft: zone.name } });
    },

    setRenameDraft: (draft) => set(({ renaming }) => (renaming ? { renaming: { ...renaming, draft } } : {})),

    cancelRename: () => set({ renaming: null }),

    renameZone: (id, name) => {
      const trimmed = name.trim();
      if (!isValidName(trimmed)) return false;
      changeZone(id, (zone) => ({ ...zone, name: trimmed }));
      set({ renaming: null });
      return true;
    },

    removeZone: (id) => {
      ensureLoaded();
      cancelFor(id);
      const { zones, selectedId, results, failures, revealed, renaming } = get();
      const index = zones.findIndex((zone) => zone.id === id);
      if (index < 0) return;
      const rest = zones.filter((zone) => zone.id !== id);
      set({
        zones: rest,
        selectedId: selectedId === id ? (rest[Math.min(index, rest.length - 1)]?.id ?? null) : selectedId,
        results: without(results, id),
        failures: without(failures, id),
        revealed: without(revealed, id),
        renaming: renaming?.id === id ? null : renaming,
      });
      persist();
    },

    updateGeometry: (id, geometry) => {
      cancelFor(id);
      changeZone(id, (zone) => ({ ...zone, geometry }));
      set(({ failures }) => ({ failures: without(failures, id) }));
    },

    setCondition: (id, field, value) => {
      changeZone(id, (zone) => ({ ...zone, form: { ...zone.form, [field]: value } }));
      set(({ failures }) => ({ failures: without(failures, id) }));
    },

    setCoordinate: (field, value) => set(({ coordinates }) => ({ coordinates: { ...coordinates, [field]: value } })),

    setCoordinatesOpen: (coordinatesOpen) => set({ coordinatesOpen }),

    analyze: async (id) => {
      ensureLoaded();
      const zone = get().zones.find((item) => item.id === id);
      if (!zone) return;
      set(({ revealed }) => ({ revealed: { ...revealed, [id]: true } }));
      // 다시 누르면 앞의 요청은 버린다. 지금 입력에 오류가 있어도 마찬가지다.
      cancel();
      const built = buildZoneRequest(zone);
      if (!built.ok) return;

      const controller = new AbortController();
      inFlight = controller;
      set(({ failures }) => ({ pendingId: id, failures: without(failures, id) }));
      try {
        const analysis = await analyzeZone(built.request, { signal: controller.signal });
        // 그 사이에 취소했거나 다시 보냈으면 늦게 온 응답이다.
        if (inFlight !== controller) return;
        set(({ results }) => ({ results: { ...results, [id]: { request: built.request, analysis } } }));
      } catch (error) {
        if (inFlight !== controller) return;
        if (!isAbortError(error)) {
          set(({ failures }) => ({ failures: { ...failures, [id]: describeFailure(error) } }));
        }
      }
      inFlight = null;
      set({ pendingId: null });
    },

    cancelAnalysis: cancel,

    reset: () => {
      inFlight?.abort();
      inFlight = null;
      storage = null;
      set(initialZoneState());
    },
  };
});
