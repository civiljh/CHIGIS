import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/lib/api";
import { ApiError, analyzeZone, type ApiErrorKind, type ZoneAnalysis } from "@/lib/api";
import { setLanguage } from "@/lib/i18n/language";
import { emptyConditionForm } from "@/lib/zone/conditions";
import { STORAGE_KEY } from "@/lib/zone/storage";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE, deferred, memoryStorage } from "@/lib/zone/testing";
import { makeZoneAnalysis } from "@/test-utils/api-fixtures";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof Api>();
  return { ...original, analyzeZone: vi.fn() };
});

const analyze = vi.mocked(analyzeZone);
const state = () => useZoneStore.getState();

beforeEach(() => {
  state().reset();
  window.localStorage.clear();
  analyze.mockReset();
});

/** 메모리 저장소로 불러온다. */
function load(storage = memoryStorage()) {
  state().load(storage);
  return storage;
}

/** 개발 유형까지 고른 구역을 만들고 ID를 준다. */
function addZone(geometry = SQUARE): string {
  const id = state().addZone(geometry);
  if (id === null) throw new Error("구역을 만들지 못했다");
  state().setCondition(id, "developmentType", "housing");
  return id;
}

const saved = (storage: { value: () => string | null }) =>
  JSON.parse(storage.value() ?? '{"zones":[]}') as { zones: Record<string, unknown>[] };

/** 지금까지 보낸 요청의 취소 신호 */
const signals = () => analyze.mock.calls.map(([, options]) => options?.signal);

/** 부를 때마다 새로 끝낼 수 있는 응답을 준다. 취소 신호는 무시한다(늦게 온 응답). */
function pendingResponses() {
  const calls: ReturnType<typeof deferred<ZoneAnalysis>>[] = [];
  analyze.mockImplementation(() => {
    const call = deferred<ZoneAnalysis>();
    calls.push(call);
    return call.promise;
  });
  return calls;
}

describe("구역 목록", () => {
  it("저장해 둔 구역을 한 번만 불러오고 첫 구역을 고른다", () => {
    const first = memoryStorage();
    state().load(first);
    const id = addZone();
    state().reset();

    state().load(first);
    expect(state().zones.map((zone) => zone.id)).toEqual([id]);
    expect(state().selectedId).toBe(id);
    state().setCondition(id, "buildingArea", "10");

    state().load(memoryStorage());

    expect(state().zones[0]?.form.buildingArea).toBe("10");
  });

  it("이름은 구역 1부터 붙고 새 구역을 고른다. 저장한다", () => {
    const storage = load();

    const first = state().addZone(SQUARE);
    const second = state().addZone(OTHER_SQUARE);

    expect(state().zones.map((zone) => zone.name)).toEqual(["구역 1", "구역 2"]);
    expect(state().selectedId).toBe(second);
    expect(first).not.toBe(second);
    expect(saved(storage).zones.map((zone) => zone["name"])).toEqual(["구역 1", "구역 2"]);
  });

  it("10개까지만 만든다", () => {
    load();
    for (let index = 0; index < 10; index += 1) state().addZone(SQUARE);

    expect(state().addZone(SQUARE)).toBeNull();
    expect(state().zones).toHaveLength(10);
  });

  it("지운 번호를 곧바로 다시 쓰지 않는다", () => {
    load();
    addZone();
    const second = addZone();
    addZone();

    state().removeZone(second);
    state().addZone(SQUARE);

    expect(state().zones.map((zone) => zone.name)).toEqual(["구역 1", "구역 3", "구역 4"]);
  });

  it("이름은 앞뒤 공백을 빼고 1–50자만 받는다", () => {
    const storage = load();
    const id = addZone();
    state().startRename(id);

    expect(state().renameZone(id, "   ")).toBe(false);
    expect(state().renameZone(id, "가".repeat(51))).toBe(false);
    expect(state().zones[0]?.name).toBe("구역 1");

    expect(state().renameZone(id, "  첨성대 옆  ")).toBe(true);
    expect(state().zones[0]?.name).toBe("첨성대 옆");
    expect(state().renaming).toBeNull();
    expect(saved(storage).zones[0]?.["name"]).toBe("첨성대 옆");
  });

  it("지우면 결과와 오류도 지우고 옆 구역을 고른다", async () => {
    const storage = load();
    const first = addZone();
    const second = addZone(OTHER_SQUARE);
    const third = addZone();
    analyze.mockResolvedValueOnce(makeZoneAnalysis()).mockRejectedValueOnce(new ApiError("network", "끊김"));
    await state().analyze(second);
    await state().analyze(third);
    state().selectZone(second);

    state().removeZone(second);

    expect(state().zones.map((zone) => zone.id)).toEqual([first, third]);
    expect(state().selectedId).toBe(third);
    expect(state().results[second]).toBeUndefined();
    state().removeZone(third);
    expect(state().failures).toEqual({});
    expect(state().selectedId).toBe(first);
    state().removeZone(first);
    expect(state().selectedId).toBeNull();
    expect(saved(storage).zones).toEqual([]);
  });

  it("조건과 도형을 바꾸면 저장하고, 받은 결과는 남긴다", async () => {
    const storage = load();
    const id = addZone();
    analyze.mockResolvedValue(makeZoneAnalysis());
    await state().analyze(id);

    state().setCondition(id, "buildingArea", "1,000");
    state().updateGeometry(id, OTHER_SQUARE);

    expect(state().results[id]).toBeDefined();
    expect(saved(storage).zones[0]).toMatchObject({ geometry: OTHER_SQUARE, form: { buildingArea: "1,000" } });
  });

  it("저장할 수 없어도 화면에서는 쓸 수 있고, 저장하지 못했다고 알린다", () => {
    state().load({
      getItem: () => null,
      setItem: () => {
        throw new DOMException("가득 참", "QuotaExceededError");
      },
    });

    const id = addZone();

    expect(state().zones.map((zone) => zone.id)).toEqual([id]);
    expect(state().storageFailed).toBe(true);
  });

  it("저장소가 막혀 있으면 처음부터 알린다", () => {
    state().load(null);

    expect(state().loaded).toBe(true);
    expect(state().storageFailed).toBe(true);
  });

  it("읽지 못해 버린 것이 있으면 알리고 정리해서 다시 저장한다", () => {
    const storage = load(memoryStorage("{broken"));

    expect(state().storageLost).toBe(true);
    expect(saved(storage).zones).toEqual([]);
  });

  it("불러오기 전에 구역을 만들어도 저장해 둔 것을 덮어쓰지 않는다", () => {
    state().load(window.localStorage);
    const kept = addZone();
    state().reset();

    state().addZone(OTHER_SQUARE);

    expect(state().zones.map((zone) => zone.id)).toContain(kept);
    expect(state().zones).toHaveLength(2);
    expect(window.localStorage.getItem(STORAGE_KEY)).toContain(kept);
  });
});

describe("분석 요청", () => {
  it("보낸 요청과 결과를 구역에 둔다", async () => {
    load();
    const id = addZone();
    state().setCondition(id, "buildingArea", "12,000");
    const analysis = makeZoneAnalysis();
    analyze.mockResolvedValue(analysis);

    await state().analyze(id);

    expect(analyze).toHaveBeenCalledTimes(1);
    const [request, options] = analyze.mock.calls[0]!;
    expect(request).toMatchObject({ name: "구역 1", buffer_m: 500, conditions: { building_area_m2: 12_000 } });
    expect(options?.signal).toBeInstanceOf(AbortSignal);
    expect(state().results[id]).toEqual({ request, analysis });
    expect(state().pendingId).toBeNull();
  });

  it("보내는 동안 어느 구역인지 안다", async () => {
    load();
    const id = addZone();
    const calls = pendingResponses();

    const done = state().analyze(id);
    expect(state().pendingId).toBe(id);
    calls[0]!.resolve(makeZoneAnalysis());
    await done;

    expect(state().pendingId).toBeNull();
  });

  it("입력에 오류가 있으면 보내지 않고, 오류를 모두 보이게 한다", async () => {
    load();
    const id = state().addZone(SQUARE)!;

    await state().analyze(id);

    expect(analyze).not.toHaveBeenCalled();
    expect(state().revealed[id]).toBe(true);
    expect(state().pendingId).toBeNull();
  });

  it("다시 누르면 앞의 요청을 취소한다. 늦게 온 앞의 응답은 버린다", async () => {
    load();
    const id = addZone();
    const calls = pendingResponses();
    const late = makeZoneAnalysis({ law_checked_on: "2000-01-01" });
    const fresh = makeZoneAnalysis();

    const first = state().analyze(id);
    state().setCondition(id, "buildingArea", "1");
    const second = state().analyze(id);
    expect(signals()[0]?.aborted).toBe(true);
    expect(signals()[1]?.aborted).toBe(false);
    calls[1]!.resolve(fresh);
    await second;
    calls[0]!.resolve(late);
    await first;

    expect(state().results[id]?.analysis).toBe(fresh);
    expect(state().results[id]?.request.conditions.building_area_m2).toBe(1);
  });

  it("다시 눌렀는데 입력에 오류가 있어도 앞의 요청은 취소한다", async () => {
    load();
    const id = addZone();
    const calls = pendingResponses();

    const first = state().analyze(id);
    state().setCondition(id, "floorsAbove", "-1");
    await state().analyze(id);

    expect(signals()[0]?.aborted).toBe(true);
    expect(state().pendingId).toBeNull();
    calls[0]!.resolve(makeZoneAnalysis());
    await first;
    expect(state().results[id]).toBeUndefined();
  });

  it("다른 구역을 고르면 취소하고, 늦게 온 응답은 어느 구역에도 넣지 않는다", async () => {
    load();
    const first = addZone();
    const second = addZone(OTHER_SQUARE);
    state().selectZone(first);
    const calls = pendingResponses();

    const done = state().analyze(first);
    state().selectZone(second);
    expect(signals()[0]?.aborted).toBe(true);
    expect(state().pendingId).toBeNull();
    calls[0]!.resolve(makeZoneAnalysis());
    await done;

    expect(state().results).toEqual({});
    expect(state().failures).toEqual({});
  });

  it("같은 구역을 다시 고르면 그대로 둔다", async () => {
    load();
    const id = addZone();
    pendingResponses();

    void state().analyze(id);
    state().selectZone(id);

    expect(signals()[0]?.aborted).toBe(false);
  });

  it.each<[string, (id: string) => void]>([
    ["새 구역을 만들면", () => state().addZone(OTHER_SQUARE)],
    ["도형을 바꾸면", (id) => state().updateGeometry(id, OTHER_SQUARE)],
    ["지우면", (id) => state().removeZone(id)],
    ["취소하면", () => state().cancelAnalysis()],
  ])("%s 취소한다", async (_, change) => {
    load();
    const id = addZone();
    const calls = pendingResponses();

    const done = state().analyze(id);
    change(id);
    expect(signals()[0]?.aborted).toBe(true);
    expect(state().pendingId).toBeNull();
    calls[0]!.resolve(makeZoneAnalysis());
    await done;

    expect(state().results[id]).toBeUndefined();
  });

  it("이름이나 조건을 바꾸면 취소하지 않는다", async () => {
    load();
    const id = addZone();
    const calls = pendingResponses();

    const done = state().analyze(id);
    state().renameZone(id, "새 이름");
    state().setCondition(id, "floorsAbove", "3");
    expect(signals()[0]?.aborted).toBe(false);
    calls[0]!.resolve(makeZoneAnalysis());
    await done;

    expect(state().results[id]).toBeDefined();
  });

  it("결과는 저장하지 않는다", async () => {
    const storage = load();
    const id = addZone();
    analyze.mockResolvedValue(makeZoneAnalysis());

    await state().analyze(id);
    state().setCondition(id, "floorsAbove", "2");

    expect(storage.value()).not.toContain("recommendation");
    expect(Object.keys(saved(storage).zones[0] ?? {})).toEqual(["id", "name", "geometry", "form"]);
  });

  it("없는 구역은 무시한다", async () => {
    load();

    await state().analyze("없는 구역");

    expect(analyze).not.toHaveBeenCalled();
  });
});

describe("분석 실패", () => {
  async function fail(error: unknown): Promise<string> {
    load();
    const id = addZone();
    analyze.mockRejectedValue(error);
    await state().analyze(id);
    return id;
  }

  it.each<[ApiErrorKind, number | null]>([
    ["network", null],
    ["timeout", null],
    ["server", 503],
    ["format", 200],
  ])("%s 오류는 문장을 그대로 두고 다시 시도할 수 있다", async (kind, status) => {
    const id = await fail(new ApiError(kind, `${kind} 문장`, { status }));

    expect(state().failures[id]).toEqual({ kind, message: `${kind} 문장`, reason: null, retryable: true });
    expect(state().pendingId).toBeNull();
    expect(state().results[id]).toBeUndefined();
    expect(state().zones).toHaveLength(1);
  });

  it.each([
    "zone_invalid_geometry",
    "zone_too_small",
    "zone_too_large",
    "zone_outside_study_area",
    "zone_not_analyzable",
  ])("%s는 서버가 준 문장을 보이고 다시 시도 버튼을 두지 않는다", async (code) => {
    const details = code === "zone_invalid_geometry" ? { reason: "선이 서로 교차합니다." } : null;

    const id = await fail(new ApiError("server", "서버의 문장", { status: 422, code, details }));

    expect(state().failures[id]).toEqual({
      kind: "server",
      message: "서버의 문장",
      reason: code === "zone_invalid_geometry" ? "선이 서로 교차합니다." : null,
      retryable: false,
    });
  });

  it.each([
    [429, "too_many_requests", true],
    [413, "payload_too_large", false],
    [422, "zone_too_large", false],
  ])("%i(%s)의 다시 시도: %s", async (status, code, retryable) => {
    const id = await fail(new ApiError("server", "서버의 문장", { status, code }));

    expect(state().failures[id]).toEqual({ kind: "server", message: "서버의 문장", reason: null, retryable });
  });

  it("이유가 글자가 아니면 보이지 않는다", async () => {
    const id = await fail(new ApiError("server", "서버의 문장", { status: 422, details: { reason: 1 } }));

    expect(state().failures[id]?.reason).toBeNull();
  });

  it("취소(AbortError)는 실패가 아니다", async () => {
    const id = await fail(new DOMException("취소", "AbortError"));

    expect(state().failures[id]).toBeUndefined();
    expect(state().pendingId).toBeNull();
  });

  it("알 수 없는 오류는 일반 문장으로 알린다", async () => {
    const id = await fail(new TypeError("bug"));

    expect(state().failures[id]).toEqual({
      kind: "unknown",
      message: "분석 결과를 처리하지 못했습니다. 다시 시도해 주세요.",
      reason: null,
      retryable: true,
    });
  });

  it("조건이나 도형을 바꾸면 앞의 실패를 지운다", async () => {
    const id = await fail(new ApiError("network", "끊김"));
    state().setCondition(id, "buildingArea", "3");
    expect(state().failures[id]).toBeUndefined();

    await state().analyze(id);
    state().updateGeometry(id, OTHER_SQUARE);

    expect(state().failures[id]).toBeUndefined();
  });

  it("다시 보내면 앞의 실패를 지운다", async () => {
    const id = await fail(new ApiError("network", "끊김"));
    pendingResponses();

    void state().analyze(id);

    expect(state().failures[id]).toBeUndefined();
  });
});

describe("좌표 입력", () => {
  it("입력값과 펼침 상태를 둔다", () => {
    state().setCoordinate("lon", "129.2");
    state().setCoordinatesOpen(true);

    expect(state().coordinates.lon).toBe("129.2");
    expect(state().coordinatesOpen).toBe(true);
  });
});

describe("여러 구역을 한 번에 더하기", () => {
  const item = (name: string | null, geometry = SQUARE, form: ReturnType<typeof emptyConditionForm> | null = null) => ({
    name,
    geometry,
    form,
  });

  it("남은 자리만큼 앞에서부터 더하고, 첫 번째를 고르고, 한 번 저장한다", () => {
    const storage = load();
    for (let index = 0; index < 8; index += 1) state().addZone(SQUARE);
    const setItem = vi.spyOn(storage, "setItem");

    const ids = state().addZones([item("가"), item("나", OTHER_SQUARE), item("다")]);

    expect(ids).toHaveLength(2);
    expect(state().zones.map((zone) => zone.name).slice(8)).toEqual(["가", "나"]);
    expect(state().selectedId).toBe(ids[0]);
    expect(state().zones[9]).toMatchObject({ geometry: OTHER_SQUARE, form: emptyConditionForm() });
    expect(setItem).toHaveBeenCalledOnce();
    expect(saved(storage).zones).toHaveLength(10);
  });

  it("자리가 없으면 아무것도 바꾸지 않는다", () => {
    load();
    for (let index = 0; index < 10; index += 1) state().addZone(SQUARE);
    const before = state().zones;
    const selected = state().selectedId;

    expect(state().addZones([item("가")])).toEqual([]);

    expect(state().zones).toBe(before);
    expect(state().selectedId).toBe(selected);
  });

  it("이름이 없으면 지금 있는 이름과 함께 들어오는 이름을 피해 자동으로 붙인다", () => {
    load();
    state().addZone(SQUARE);

    state().addZones([item(null), item("구역 5"), item(null), item("  "), item("가".repeat(51))]);

    expect(state().zones.map((zone) => zone.name)).toEqual(["구역 1", "구역 6", "구역 5", "구역 7", "구역 8", "구역 9"]);
  });

  it("조건은 새 객체로 넣고, 저장해 두었다 다시 읽을 수 있다", () => {
    const storage = load();
    const form = { ...emptyConditionForm(), developmentType: "road" as const, buffer: "700" };

    state().addZones([item("가", SQUARE, form)]);
    form.buffer = "900";

    expect(state().zones[0]!.form).toEqual({ ...emptyConditionForm(), developmentType: "road", buffer: "700" });
    state().reset();
    state().load(storage);
    expect(state().zones.map((zone) => [zone.name, zone.form.buffer])).toEqual([["가", "700"]]);
  });

  it("보내던 분석은 취소하고 이름 바꾸기를 끝낸다", async () => {
    load();
    const id = addZone();
    pendingResponses();
    void state().analyze(id);
    state().startRename(id);

    state().addZones([item("가")]);

    expect(signals()[0]?.aborted).toBe(true);
    expect(state().pendingId).toBeNull();
    expect(state().renaming).toBeNull();
  });
});

describe("언어를 바꿀 때", () => {
  // 언어를 되돌릴 때 다시 받지 않도록 구역을 먼저 비운다.
  afterEach(() => {
    state().reset();
    setLanguage("ko");
  });

  /** 구역 하나를 한국어로 분석해 둔다. */
  async function analyzed(): Promise<string> {
    load();
    const id = addZone();
    analyze.mockResolvedValueOnce(makeZoneAnalysis());
    await state().analyze(id);
    return id;
  }

  /** 영어로 다시 받은 응답. 분석 시각은 새것이다. */
  const translated = (analysisId?: string): ZoneAnalysis => {
    const base = makeZoneAnalysis();
    return makeZoneAnalysis({
      analyzed_at: "2027-01-01T00:00:00Z",
      recommendation: { key: "consult_first", text: "Consult before design.", notes: [] },
      ...(analysisId === undefined ? {} : { analysis: { ...base.analysis, analysis_id: analysisId } }),
    });
  };

  it("같은 요청으로 다시 받아 서버 문장만 바꾼다. 받는 동안은 앞의 결과를 두고 분석 시각은 처음 것이다", async () => {
    const id = await analyzed();
    const before = state().results[id]!;
    const answer = deferred<ZoneAnalysis>();
    analyze.mockReturnValueOnce(answer.promise);

    setLanguage("en");

    expect(analyze.mock.calls[1]?.[0]).toBe(before.request);
    expect(state().results[id]).toBe(before);
    answer.resolve(translated());
    await vi.waitFor(() => expect(state().results[id]?.analysis.recommendation.text).toBe("Consult before design."));
    expect(state().results[id]?.analysis.analyzed_at).toBe(before.analysis.analyzed_at);
  });

  it.each<[string, () => Promise<ZoneAnalysis>]>([
    ["분석 ID가 다르면", () => Promise.resolve(translated("R2-1111111111"))],
    ["받지 못하면", () => Promise.reject(new ApiError("network", "연결 실패"))],
  ])("%s 앞의 결과를 그대로 둔다", async (_, answer) => {
    const id = await analyzed();
    const before = state().results[id];
    analyze.mockImplementationOnce(answer);

    setLanguage("en");
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(analyze).toHaveBeenCalledTimes(2);
    expect(state().results[id]).toBe(before);
  });

  it("분석한 뒤에 고쳐 다시 분석해야 하는 구역은 받지 않는다", async () => {
    const id = await analyzed();
    state().setCondition(id, "buildingArea", "10");

    setLanguage("en");

    expect(analyze).toHaveBeenCalledTimes(1);
  });
});
