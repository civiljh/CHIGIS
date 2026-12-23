import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, analyzeZone, getCell, getMeta, type ZoneRequest } from "@/lib/api";
import { makeCell, makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { jsonResponse } from "@/test-utils/fetch";

const ZONE_REQUEST: ZoneRequest = {
  name: "시험 구역",
  geometry: { type: "Polygon", coordinates: [[[0, 0], [0, 1], [1, 1], [0, 0]]] },
  conditions: { development_type: "other" },
};

type Segment = string | number;
type Read = (body: unknown) => Promise<unknown>;

const answer = (body: unknown) => async () => jsonResponse(body);

const ENDPOINTS: Record<"meta" | "cells" | "zones", { make: () => unknown; read: Read }> = {
  meta: { make: () => makeMeta(), read: (body) => getMeta({ fetchFn: answer(body) }) },
  // 시험용 격자에는 경고가 없어 하나를 넣는다. 그래야 아래의 "모든 항목" 시험이 경고의 항목까지 닿는다.
  cells: {
    make: () => makeCell({ warnings: [{ code: "far_from_known_sites", message: "시험용 경고" }] }),
    read: (body) => getCell("x", { fetchFn: answer(body) }),
  },
  zones: { make: () => makeZoneAnalysis(), read: (body) => analyzeZone(ZONE_REQUEST, { fetchFn: answer(body) }) },
};

/** docs/API.md 1장 "`null`이 될 수 있는 항목" 표. 배열 번호는 `[]`로 적는다. */
const NULLABLE: Record<keyof typeof ENDPOINTS, RegExp[]> = {
  meta: [
    /^validation$/,
    /^validation\.(captured|comparisons\[\]\.captured|by_distance\[\]\.(full|proximity_only|environment_only)|by_year\[\]\.(later|later_apart)\.(full|proximity_only|environment_only))\[\]\.(site_percent|low|high)$/,
    /^sources\[\]\.retrieved_at$/,
    /^model_comparison$/,
    // 서버의 형식(api/meta.py의 `CapturedOut`)은 검증 결과와 같아 셀 유산이 없으면 `null`일 수 있다.
    /^model_comparison\.by_buffer\[\]\.(full|environment_only)\.(current|random_forest|xgboost|ensemble)\[\]\.(site_percent|low|high)$/,
  ],
  cells: [
    /^types\[\]\.components\[\]\.factors\[\]\.(range_min|range_max|site_percent|area_percent)$/,
    /^heritage\.nearest$/,
    /^heritage\.(overlaps\[\]|nearest)\.(type|era)$/,
  ],
  zones: [
    /^heritage\.nearest$/,
    /^heritage\.(overlaps\[\]|nearby\[\]|nearest)\.(type|era)$/,
    /^surroundings\.(risk|environment|types|confidence|uncertainty)$/,
    /^impact\.conditions\.(building_area_m2|infrastructure_area_m2|floors_above|floors_below|excavation_depth_m)$/,
    /^impact\.excavation_volume_m3$/,
    /^impact\.avoidable_by_layout$/,
  ],
};

function pathText(path: readonly Segment[]): string {
  return path.reduce<string>((text, part) => (typeof part === "number" ? `${text}[${part}]` : text ? `${text}.${part}` : part), "");
}

/** 배열 번호를 지운 모양 */
function shapeOf(path: readonly Segment[]): string {
  return pathText(path).replace(/\[\d+\]/g, "[]");
}

/** 맨 위를 뺀 모든 위치 */
function allPaths(value: unknown, prefix: Segment[] = []): Segment[][] {
  if (typeof value !== "object" || value === null) return [];
  const entries: [Segment, unknown][] = Array.isArray(value)
    ? value.map((item, index) => [index, item])
    : Object.entries(value);
  return entries.flatMap(([key, item]) => [[...prefix, key], ...allPaths(item, [...prefix, key])]);
}

type Change = { set: unknown } | "delete";

function changed(body: unknown, path: readonly Segment[], change: Change): unknown {
  const copy = structuredClone(body);
  let parent = copy as Record<Segment, unknown>;
  for (const part of path.slice(0, -1)) parent = parent[part] as Record<Segment, unknown>;
  const last = path[path.length - 1] as Segment;
  if (change === "delete") delete parent[last];
  else parent[last] = change.set;
  return copy;
}

function valueAt(body: unknown, path: readonly Segment[]): unknown {
  return path.reduce<unknown>((value, part) => (value as Record<Segment, unknown>)[part], body);
}

/** 그 항목이 받아들이지 않는 종류의 값 */
function wrongFor(value: unknown): unknown {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? "x" : { unexpected: true };
}

/** 형식 오류면 문제가 된 위치, 통과하면 null */
async function formatErrorPath(read: Read, body: unknown): Promise<string | null> {
  try {
    await read(body);
    return null;
  } catch (error) {
    if (error instanceof ApiError && error.kind === "format") return error.path;
    throw error;
  }
}

beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe.each(Object.keys(ENDPOINTS) as (keyof typeof ENDPOINTS)[])("%s 응답의 형식 확인", (name) => {
  const { make, read } = ENDPOINTS[name];
  const paths = allPaths(make());

  it("시험용 자료는 그대로 통과한다", async () => {
    expect(await formatErrorPath(read, make())).toBeNull();
  });

  it("항목이 빠지면 그 위치를 알린다(모든 항목)", { timeout: 30_000 }, async () => {
    const keys = paths.filter((path) => typeof path[path.length - 1] === "string");
    expect(keys.length).toBeGreaterThan(20);
    for (const path of keys) {
      expect(await formatErrorPath(read, changed(make(), path, "delete")), pathText(path)).toBe(pathText(path));
    }
  });

  it("종류가 다르면 그 위치를 알린다(모든 항목)", { timeout: 30_000 }, async () => {
    for (const path of paths) {
      const body = make();
      const wrong = wrongFor(valueAt(body, path));
      expect(await formatErrorPath(read, changed(body, path, { set: wrong })), pathText(path)).toBe(pathText(path));
    }
  });

  it("null은 API 문서의 표에 있는 항목만 받아들인다(모든 항목)", { timeout: 30_000 }, async () => {
    for (const path of paths) {
      const allowed = NULLABLE[name].some((pattern) => pattern.test(shapeOf(path)));
      const result = await formatErrorPath(read, changed(make(), path, { set: null }));
      expect(result, pathText(path)).toBe(allowed ? null : pathText(path));
    }
  });

  it("표의 모든 줄이 시험용 자료에 있는 항목이다", () => {
    const shapes = paths.map(shapeOf);
    for (const pattern of NULLABLE[name]) {
      expect(shapes.some((shape) => pattern.test(shape)), String(pattern)).toBe(true);
    }
  });

  it("맨 위가 객체가 아니면 형식 오류다", async () => {
    for (const body of [null, [], "x", 1, true]) {
      expect(await formatErrorPath(read, body)).toBe("body");
    }
  });
});

describe("문서에 없는 항목", () => {
  it("더 있어도 괜찮다", async () => {
    const meta = { ...makeMeta(), extra: 1, grid: { ...makeMeta().grid, note: "x" } };
    await expect(ENDPOINTS.meta.read(meta)).resolves.toMatchObject({ extra: 1 });

    const cell = makeCell();
    const body = { ...cell, extra: {}, risk: { ...cell.risk, rank: 3 } };
    await expect(ENDPOINTS.cells.read(body)).resolves.toMatchObject({ risk: { rank: 3 } });
  });
});

describe("표의 null이 함께 오는 정상 응답", () => {
  it("모델 비교를 하지 않은 분석", async () => {
    await expect(ENDPOINTS.meta.read(makeMeta({ model_comparison: null }))).resolves.toMatchObject({
      model_comparison: null,
    });
  });

  it("검증을 건너뛰고 만든 분석", async () => {
    await expect(ENDPOINTS.meta.read(makeMeta({ validation: null }))).resolves.toMatchObject({ validation: null });
  });

  it("지정·보호구역이 하나도 없고 자연유산 유형이 없는 곳", async () => {
    await expect(ENDPOINTS.cells.read(makeCell({ heritage: { overlaps: [], nearest: null } }))).resolves.toBeTruthy();
    const natural = { code: "1", name: "시험용 자연유산", designation: "천연기념물", zone: "designated" as const, type: null, era: null };
    await expect(
      ENDPOINTS.cells.read(makeCell({ heritage: { overlaps: [natural], nearest: { ...natural, distance_m: 0 } } })),
    ).resolves.toBeTruthy();
  });

  it("둘레에 분석할 육지가 없는 구역은 다섯 지표가 모두 null이다", async () => {
    const surroundings = { buffer_m: 500, area_m2: 0, risk: null, environment: null, types: null, confidence: null, uncertainty: null };
    await expect(ENDPOINTS.zones.read(makeZoneAnalysis({ surroundings }))).resolves.toMatchObject({ surroundings });
  });

  it("개발 조건을 비우고 '높음' 이상 구간이 없는 구역", async () => {
    const base = makeZoneAnalysis().impact;
    const impact = {
      ...base,
      conditions: {
        development_type: "road" as const,
        building_area_m2: null,
        infrastructure_area_m2: null,
        floors_above: null,
        floors_below: null,
        excavation_depth_m: null,
      },
      excavation_volume_m3: null,
      avoidable_by_layout: null,
    };
    await expect(ENDPOINTS.zones.read(makeZoneAnalysis({ impact }))).resolves.toMatchObject({ impact });
  });
});

/** `build`가 만든 응답에서 `path`를 `value`로 바꾸면 `expected` 위치의 형식 오류가 난다. */
type Case = [label: string, path: Segment[], value: unknown, expected?: string];

async function expectRejected(name: keyof typeof ENDPOINTS, [, path, value, expected]: Case): Promise<void> {
  const body = changed(ENDPOINTS[name].make(), path, { set: value });
  expect(await formatErrorPath(ENDPOINTS[name].read, body)).toBe(expected ?? pathText(path));
}

const without = <T>(list: readonly T[], index: number): T[] => list.filter((_item, i) => i !== index);
const swapped = <T>(list: readonly T[], a: number, b: number): T[] =>
  list.map((item, i) => (i === a ? (list[b] as T) : i === b ? (list[a] as T) : item));

describe("개수와 순서가 정해진 것 (meta)", () => {
  const meta = makeMeta();
  const validation = meta.validation as NonNullable<typeof meta.validation>;
  const comparison = meta.model_comparison as NonNullable<typeof meta.model_comparison>;
  const adopted = comparison.adoption.models;
  const risk = meta.metrics[0] as (typeof meta.metrics)[number];
  it.each<Case>([
    ["지표가 2개", ["metrics"], without(meta.metrics, 2)],
    ["지표가 겹침", ["metrics"], [meta.metrics[0], meta.metrics[0], meta.metrics[2]]],
    ["유형이 3개", ["heritage_types"], without(meta.heritage_types, 0)],
    ["유형이 겹침", ["heritage_types"], [...without(meta.heritage_types, 0), meta.heritage_types[1]]],
    ["등급이 4개", ["metrics", 0, "classes"], without(risk.classes, 4)],
    ["등급이 6개", ["metrics", 0, "classes"], [...risk.classes, risk.classes[4]]],
    ["등급 순서가 바뀜", ["metrics", 0, "classes"], swapped(risk.classes, 1, 2), "metrics[0].classes[1].level"],
    ["첫 구간이 0에서 시작하지 않음", ["metrics", 0, "classes", 0, "min"], 1],
    ["구간이 이어지지 않음", ["metrics", 0, "classes", 2, "min"], 66],
    ["구간이 비어 있음", ["metrics", 0, "classes", 1, "max"], 35],
    ["마지막 구간이 100에서 끝나지 않음", ["metrics", 0, "classes", 4, "max"], 99],
    ["검증의 면적 비율이 3개", ["validation", "captured"], without(validation.captured, 0)],
    ["거리별 검증이 4개", ["validation", "by_distance"], without(validation.by_distance, 0)],
    ["거리별 검증의 비율이 3개", ["validation", "by_distance", 0, "full"], without(validation.captured, 0)],
    ["연도별 검증이 3개", ["validation", "by_year"], without(validation.by_year, 0)],
    ["범위의 값이 3개", ["study_area", "bounds"], [1, 2, 3]],
    ["비교한 모델이 3개", ["model_comparison", "models"], without(comparison.models, 3)],
    ["채택 결과가 겹침", ["model_comparison", "adoption", "models"], [adopted[0], adopted[0], adopted[2]]],
  ])("%s", async (...row) => {
    await expectRejected("meta", row);
  });
});

describe("개수와 순서가 정해진 것 (cells, zones)", () => {
  const cell = makeCell();
  const zone = makeZoneAnalysis();
  const share = zone.inside.risk.classes;
  it.each<Case>([
    ["감점이 5개", ["confidence", "deductions"], without(cell.confidence.deductions, 0)],
    ["감점이 7개", ["confidence", "deductions"], [...cell.confidence.deductions, cell.confidence.deductions[0]]],
    ["유형이 3개", ["types"], without(cell.types, 0)],
    ["유형이 겹침", ["types"], [...without(cell.types, 0), cell.types[1]]],
    ["좌표에 값이 하나", ["polygon", "coordinates", 0, 0], [129]],
    ["좌표에 값이 셋", ["polygon", "coordinates", 0, 0], [129, 35, 0]],
  ])("cells: %s", async (...row) => {
    await expectRejected("cells", row);
  });

  it.each<Case>([
    ["등급별 면적이 4개", ["inside", "risk", "classes"], without(share, 4)],
    ["등급별 면적의 순서", ["inside", "risk", "classes"], swapped(share, 0, 1), "inside.risk.classes[0].level"],
    ["유형이 3개", ["inside", "types"], without(zone.inside.types, 0)],
    ["둘레의 유형이 3개", ["surroundings", "types"], without(zone.inside.types, 0)],
    ["지형 값이 2개", ["terrain"], without(zone.terrain, 0)],
    ["지형 값의 순서", ["terrain"], swapped(zone.terrain, 0, 1), "terrain[0].key"],
    ["범위의 값이 5개", ["zone", "bounds"], [1, 2, 3, 4, 5]],
  ])("zones: %s", async (...row) => {
    await expectRejected("zones", row);
  });
});

describe("값의 범위와 종류", () => {
  it.each<Case>([
    ["점수가 100을 넘음", ["risk", "score"], 100.1],
    ["점수가 음수", ["environment", "score"], -0.1],
    ["유형 점수가 범위 밖", ["types", 0, "score"], 101],
    ["요소 점수가 범위 밖", ["types", 0, "components", 1, "score"], -1],
    ["등급이 0", ["confidence", "level"], 0],
    ["등급이 6", ["uncertainty", "level"], 6],
    ["등급이 정수가 아님", ["risk", "level"], 2.5],
    ["입지 규칙 등급이 6", ["types", 0, "components", 2, "grades", 0, "grade"], 6],
    ["모르는 데이터 상태", ["analysis", "data_status"], "fake"],
    ["날짜가 아님", ["analysis", "created_at"], "어제"],
    ["모르는 요소", ["types", 0, "components", 0, "key"], "other"],
    ["모르는 유형", ["risk", "dominant_type"], "palace"],
    ["모르는 유산 유형", ["heritage", "nearest", "type"], "palace"],
    ["모르는 구역 종류", ["heritage", "nearest", "zone"], "buffer"],
    ["모르는 감점 범위", ["confidence", "deductions", 0, "scope"], "town"],
    ["면이 아님", ["polygon", "type"], "Point"],
  ])("cells: %s", async (...row) => {
    await expectRejected("cells", row);
  });

  it.each<Case>([
    ["평균이 범위 밖", ["inside", "risk", "mean"], 100.5],
    ["최솟값이 범위 밖", ["inside", "confidence", "min"], -5],
    ["모르는 확인 상태", ["checks", 0, "status"], "applies"],
    ["모르는 개발 유형", ["impact", "conditions", "development_type"], "park"],
    ["날짜가 아님", ["law_checked_on"], "지난달"],
    ["분석 시각이 날짜가 아님", ["analyzed_at"], ""],
  ])("zones: %s", async (...row) => {
    await expectRejected("zones", row);
  });
});
