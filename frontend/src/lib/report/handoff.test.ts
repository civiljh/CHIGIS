import { describe, expect, it } from "vitest";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { SQUARE } from "@/lib/zone/testing";
import { makeZoneAnalysis } from "@/test-utils/api-fixtures";
import {
  MAX_REPORTS,
  REPORT_KEY_PREFIX,
  createReportId,
  readReport,
  reportHref,
  reportIdFromHash,
  saveReport,
  type ReportStorage,
} from "./handoff";

const CREATED = "2026-12-22T05:00:00.000Z";

function memory(initial: Record<string, string> = {}): ReportStorage & { entries: Map<string, string> } {
  const entries = new Map(Object.entries(initial));
  return {
    entries,
    get length() {
      return entries.size;
    },
    key: (index) => [...entries.keys()][index] ?? null,
    getItem: (key) => entries.get(key) ?? null,
    setItem: (key, value) => {
      entries.set(key, value);
    },
    removeItem: (key) => {
      entries.delete(key);
    },
  };
}

function input(overrides: Partial<ZoneReportInput> = {}): ZoneReportInput {
  return {
    zone: { name: "시험 구역 1", geometry: SQUARE },
    request: {
      name: "시험 구역 1",
      geometry: SQUARE,
      buffer_m: 500,
      conditions: {
        development_type: "housing",
        building_area_m2: 12_000,
        infrastructure_area_m2: null,
        floors_above: 15,
        floors_below: null,
        excavation_depth_m: 8,
      },
    },
    analysis: makeZoneAnalysis(),
    ...overrides,
  };
}

const stored = (value: unknown) => memory({ [`${REPORT_KEY_PREFIX}abcdefgh`]: JSON.stringify(value) });
const reportKeys = (storage: { entries: Map<string, string> }) =>
  [...storage.entries.keys()].filter((key) => key.startsWith(REPORT_KEY_PREFIX));
const timeOf = (minute: number) => `2026-12-22T05:${String(minute).padStart(2, "0")}:00.000Z`;

describe("보고서 주소", () => {
  it("무작위 8자리를 만들고 해시에서 다시 읽는다", () => {
    const ids = Array.from({ length: 200 }, () => createReportId());

    expect(new Set(ids).size).toBe(ids.length);
    for (const id of ids) {
      expect(id).toMatch(/^[a-z2-7]{8}$/);
      expect(reportIdFromHash(`#${id}`)).toBe(id);
    }
  });

  it("주소에는 그 8자리만 있고 좌표·격자 ID·구역 이름이 없다", () => {
    const report = input();
    const id = createReportId();
    const href = reportHref(id);

    expect(href).toBe(`/report/#${id}`);
    for (const secret of ["129.3", "35.9", report.zone.name, report.analysis.inside.risk.max_cell_id]) {
      expect(href).not.toContain(secret);
    }
  });

  it.each(["", "#", "#abcdefg", "#abcdefghi", "#ABCDEFGH", "#abcdefg1", "#../../../x", "#abcd efg"])(
    "%j는 보고서 이름이 아니다",
    (hash) => {
      expect(reportIdFromHash(hash)).toBeNull();
    },
  );
});

describe("보고서 자료 저장과 읽기", () => {
  it("저장한 자료와 만든 시각을 그대로 읽는다", () => {
    const storage = memory();
    const report = input();

    expect(saveReport(storage, "abcdefgh", report, CREATED)).toBe(true);

    expect(readReport(storage, "abcdefgh")).toEqual({ status: "ready", input: report, createdAt: CREATED });
  });

  it("요청에서 생략한 숫자 항목과 주변 거리는 없어도 읽는다", () => {
    const storage = memory();
    const report = input({
      request: { name: "시험 구역 1", geometry: SQUARE, conditions: { development_type: "road" } },
    });
    saveReport(storage, "abcdefgh", report, CREATED);

    expect(readReport(storage, "abcdefgh")).toEqual({ status: "ready", input: report, createdAt: CREATED });
  });

  it("저장한 것이 없거나 저장소를 쓸 수 없으면 '없음'이다", () => {
    const blocked: ReportStorage = {
      ...memory(),
      getItem: () => {
        throw new DOMException("blocked", "SecurityError");
      },
    };

    expect(readReport(memory(), "abcdefgh")).toEqual({ status: "missing" });
    expect(readReport(memory(), null)).toEqual({ status: "missing" });
    expect(readReport(null, "abcdefgh")).toEqual({ status: "missing" });
    expect(readReport(blocked, "abcdefgh")).toEqual({ status: "missing" });
  });

  it.each<[string, (report: ZoneReportInput) => unknown]>([
    ["버전이 다름", (report) => ({ version: 2, createdAt: CREATED, input: report })],
    ["만든 시각이 날짜가 아님", (report) => ({ version: 1, createdAt: "어제", input: report })],
    ["자료가 없음", () => ({ version: 1, createdAt: CREATED })],
    ["목록", () => []],
    ["구역 이름이 숫자", (report) => ({ version: 1, createdAt: CREATED, input: { ...report, zone: { ...report.zone, name: 3 } } })],
    [
      "도형이 다각형이 아님",
      (report) => ({ version: 1, createdAt: CREATED, input: { ...report, zone: { name: "a", geometry: { type: "Point", coordinates: [] } } } }),
    ],
    [
      "고리의 점이 모자람",
      (report) => ({
        version: 1,
        createdAt: CREATED,
        input: { ...report, zone: { name: "a", geometry: { type: "Polygon", coordinates: [[[129, 35], [129.1, 35], [129, 35]]] } } },
      }),
    ],
    [
      "요청의 개발 유형이 다름",
      (report) => ({
        version: 1,
        createdAt: CREATED,
        input: { ...report, request: { ...report.request, conditions: { development_type: "airport" } } },
      }),
    ],
    [
      "분석 결과의 점수가 범위 밖",
      (report) => ({
        version: 1,
        createdAt: CREATED,
        input: {
          ...report,
          analysis: { ...report.analysis, inside: { ...report.analysis.inside, risk: { ...report.analysis.inside.risk, mean: 101 } } },
        },
      }),
    ],
    [
      "분석 결과의 항목이 빠짐",
      (report) => ({ version: 1, createdAt: CREATED, input: { ...report, analysis: { ...report.analysis, checks: undefined } } }),
    ],
  ])("%s이면 '깨짐'이다", (_, make) => {
    expect(readReport(stored(make(input())), "abcdefgh")).toEqual({ status: "broken" });
  });

  it("JSON이 아니면 '깨짐'이다", () => {
    const storage = memory({ [`${REPORT_KEY_PREFIX}abcdefgh`]: "{" });

    expect(readReport(storage, "abcdefgh")).toEqual({ status: "broken" });
  });

  it("최근 5건만 남기고 다른 저장 항목은 건드리지 않는다", () => {
    const storage = memory({ "chigis.zones.v1": "구역 목록", other: "1" });
    const ids = ["aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd", "eeeeeeee", "ffffffff"];

    ids.forEach((id, index) => saveReport(storage, id, input(), timeOf(index)));

    expect(MAX_REPORTS).toBe(5);
    expect(reportKeys(storage)).toHaveLength(5);
    expect(readReport(storage, "aaaaaaaa")).toEqual({ status: "missing" });
    for (const id of ids.slice(1)) expect(readReport(storage, id).status).toBe("ready");
    expect(storage.entries.get("chigis.zones.v1")).toBe("구역 목록");
    expect(storage.entries.get("other")).toBe("1");
  });

  it("지우는 순서는 만든 시각이고 방금 저장한 것은 언제나 남긴다", () => {
    const storage = memory();
    for (const [index, id] of ["aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd", "eeeeeeee"].entries()) {
      saveReport(storage, id, input(), timeOf(10 + index));
    }

    // 시계가 뒤로 간 경우에도 방금 누른 보고서는 열려야 한다.
    saveReport(storage, "ffffffff", input(), timeOf(0));

    expect(readReport(storage, "ffffffff").status).toBe("ready");
    expect(readReport(storage, "aaaaaaaa")).toEqual({ status: "missing" });
    expect(reportKeys(storage)).toHaveLength(5);
  });

  it("읽을 수 없는 예전 항목부터 지운다", () => {
    const storage = memory({ [`${REPORT_KEY_PREFIX}zzzzzzzz`]: "{" });
    for (const [index, id] of ["aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd", "eeeeeeee"].entries()) {
      saveReport(storage, id, input(), timeOf(index));
    }

    expect(storage.entries.has(`${REPORT_KEY_PREFIX}zzzzzzzz`)).toBe(false);
    expect(reportKeys(storage)).toHaveLength(5);
  });

  it("저장하지 못하면 false를 주고 예전 보고서를 지우지 않는다", () => {
    const storage = memory();
    for (const [index, id] of ["aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd", "eeeeeeee"].entries()) {
      saveReport(storage, id, input(), timeOf(index));
    }
    const full: ReportStorage = {
      ...storage,
      get length() {
        return storage.length;
      },
      setItem: () => {
        throw new DOMException("full", "QuotaExceededError");
      },
    };

    expect(saveReport(full, "ffffffff", input(), timeOf(30))).toBe(false);
    expect(saveReport(null, "ffffffff", input(), timeOf(30))).toBe(false);
    expect(reportKeys(storage)).toHaveLength(5);
  });

  it("예전 항목을 지우지 못해도 저장에는 성공한다", () => {
    const storage = memory();
    for (const [index, id] of ["aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd", "eeeeeeee"].entries()) {
      saveReport(storage, id, input(), timeOf(index));
    }
    const stubborn: ReportStorage = {
      ...storage,
      get length() {
        return storage.length;
      },
      removeItem: () => {
        throw new DOMException("no", "SecurityError");
      },
    };

    expect(saveReport(stubborn, "ffffffff", input(), timeOf(30))).toBe(true);
    expect(readReport(storage, "ffffffff").status).toBe("ready");
  });
});
