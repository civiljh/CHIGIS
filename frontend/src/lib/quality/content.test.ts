import { describe, expect, it } from "vitest";
import type { Dataset, SourceInfo } from "@/lib/api";
import { makeDataset, makeDatasets, makeMeta, makeQualityCheck, qualityOf } from "@/test-utils/api-fixtures";
import {
  datasetSections,
  expectedText,
  hasProblemChecks,
  known,
  sortChecks,
  splitItems,
  summaryValues,
} from "./content";

const source = (dataset_id: string): SourceInfo => ({ dataset_id, title: "제목", attribution: [], retrieved_at: null });
const idsOf = (datasets: readonly Dataset[]) => datasets.map((item) => item.dataset_id);
const sectionsOf = (datasets: readonly Dataset[], sources: readonly SourceInfo[] | null) =>
  datasetSections(datasets, sources).map((section) => [section.key, idsOf(section.datasets)]);

const UNFETCHED = { fetched: false, retrieved_at: null, record_count: null, quality: null } as const;

describe("datasetSections", () => {
  it("분석 정보의 출처에 있는 자료를 쓴 자료로 나누고 서버의 순서를 지킨다", () => {
    const sections = datasetSections(makeDatasets(), makeMeta().sources);

    expect(sections.map((section) => [section.heading, section.note, idsOf(section.datasets)])).toEqual([
      ["분석에 쓴 자료", null, ["test_dem", "test_other"]],
      ["분석에 쓰지 않은 자료", "위험도 계산에는 쓰지 않았습니다.", ["test_unused"]],
    ]);
  });

  it("자료 이름이 아니라 출처 목록으로만 나눈다", () => {
    expect(sectionsOf(makeDatasets(), [source("test_unused")])).toEqual([
      ["used", ["test_unused"]],
      ["unused", ["test_dem", "test_other"]],
    ]);
    expect(sectionsOf(makeDatasets(), [source("없는 자료")])).toEqual([["unused", ["test_dem", "test_other", "test_unused"]]]);
  });

  it("해당하는 자료가 없는 묶음은 만들지 않는다", () => {
    expect(sectionsOf([makeDataset()], [source("test_dem")])).toEqual([["used", ["test_dem"]]]);
  });

  it("분석 정보가 없으면 나누지 않는다", () => {
    const [section, ...rest] = datasetSections(makeDatasets(), null);

    expect(rest).toHaveLength(0);
    expect(section).toMatchObject({ key: "all", heading: null, note: null });
    expect(idsOf(section!.datasets)).toEqual(["test_dem", "test_other", "test_unused"]);
  });
});

describe("summaryValues", () => {
  it("받은 날짜는 한국 시간의 날짜, 수량은 천 단위로 끊어 단위를 붙인다", () => {
    const item = makeDataset({ retrieved_at: "2026-12-22T15:30:00Z", record_count: 53_791_920 });

    expect(summaryValues(item)).toEqual({
      org: "시험 제공 기관",
      retrieved: "2026. 12. 23.",
      validTime: "2021",
      count: "53,791,920화소",
      license: "확인함",
      checks: "확인 필요 0 · 실패 0 · 통과 1",
    });
  });

  it("검사 건수는 확인 필요, 실패, 통과를 따로 적는다", () => {
    const quality = qualityOf([
      makeQualityCheck({ status: "fail" }),
      makeQualityCheck({ status: "warn" }),
      makeQualityCheck({ status: "warn" }),
      makeQualityCheck(),
    ]);

    expect(summaryValues(makeDataset({ quality })).checks).toBe("확인 필요 2 · 실패 1 · 통과 1");
  });

  it("모르는 값은 빈칸이나 0이 아니라 알려지지 않음이고, 진짜 0은 0이다", () => {
    const item = makeDataset({ valid_time: null, record_count: 0, license_status: "unconfirmed" });

    expect(summaryValues(item)).toMatchObject({ validTime: "알려지지 않음", count: "0화소", license: "확인하지 못함" });
  });

  it.each([
    [309, "건", "309건"],
    [4, "장", "4장"],
    [4_842_258, "화소", "4,842,258화소"],
  ])("수량 %s에는 응답의 단위 %s를 붙인다", (record_count, record_unit, written) => {
    expect(summaryValues(makeDataset({ record_count, record_unit })).count).toBe(written);
  });

  it("받지 않은 자료는 아직 받지 않음이라 적는다", () => {
    expect(summaryValues(makeDataset(UNFETCHED))).toMatchObject({
      retrieved: "아직 받지 않음",
      count: "아직 받지 않음",
      checks: "아직 받지 않음",
    });
  });

  it("수집 기록에 문제가 있으면 받지 않았다고 말하지 않는다", () => {
    expect(summaryValues(makeDataset({ ...UNFETCHED, problem: "결과 파일이 없습니다." }))).toMatchObject({
      retrieved: "알려지지 않음",
      count: "알려지지 않음",
      checks: "알려지지 않음",
    });
  });
});

describe("known", () => {
  it.each([null, "", "  "])("%j은(는) 알려지지 않음이다", (value) => {
    expect(known(value)).toBe("알려지지 않음");
  });

  it("값이 있으면 그대로다", () => {
    expect(known("EPSG:5179")).toBe("EPSG:5179");
  });
});

describe("검사", () => {
  const check = (check_id: string, status: "pass" | "warn" | "fail") => makeQualityCheck({ check_id, status });

  it("실패, 확인 필요, 통과 순이며 같은 결과끼리는 순서를 지키고 원래 목록은 그대로 둔다", () => {
    const checks = [check("a", "pass"), check("b", "warn"), check("c", "fail"), check("d", "pass"), check("e", "warn")];

    expect(sortChecks(checks).map((item) => item.check_id)).toEqual(["c", "b", "e", "a", "d"]);
    expect(checks.map((item) => item.check_id)).toEqual(["a", "b", "c", "d", "e"]);
  });

  it.each([
    [[check("a", "pass")], false],
    [[check("a", "pass"), check("b", "warn")], true],
    [[check("a", "fail")], true],
  ])("확인 필요나 실패가 있으면 살펴볼 검사가 있다(%#)", (checks, expected) => {
    expect(hasProblemChecks(makeDataset({ quality: qualityOf(checks) }))).toBe(expected);
  });

  it("받지 않은 자료에는 살펴볼 검사가 없다", () => {
    expect(hasProblemChecks(makeDataset(UNFETCHED))).toBe(false);
  });

  it.each([
    ["차이 10% 이하", "차이 10% 이하"],
    [0, "0"],
    [100.0, "100"],
    [null, null],
    ["", null],
    [{ sheet_a: [1, 2] }, null],
    [["a"], null],
  ])("기대값 %j은(는) %j로 적는다", (value, written) => {
    expect(expectedText(value)).toBe(written);
  });

  it("서버가 덧붙인 '… 외 N건' 줄은 항목에서 빼고 남은 수로 읽는다", () => {
    expect(splitItems(["가", "나", "… 외 4건"])).toEqual({ listed: ["가", "나"], omitted: 4 });
  });

  it("덧붙인 줄이 없으면 모두 항목이다", () => {
    // 검사 설명의 건수(4건)와 항목 수(2)가 달라도 잘린 것이 아니다.
    expect(splitItems(["category_mid: 3건", "address: 1건"])).toEqual({
      listed: ["category_mid: 3건", "address: 1건"],
      omitted: null,
    });
    expect(splitItems(["… 외 4건", "가"])).toEqual({ listed: ["… 외 4건", "가"], omitted: null });
    expect(splitItems([])).toEqual({ listed: [], omitted: null });
  });
});
