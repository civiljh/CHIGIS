import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, getDatasets, type Dataset } from "@/lib/api";
import { makeDataset, makeDatasets, makeQualityCheck, qualityOf } from "@/test-utils/api-fixtures";
import { jsonResponse } from "@/test-utils/fetch";

const answering = (response: () => Response) => vi.fn<typeof fetch>(async () => response());
const read = (body: unknown) => getDatasets({ fetchFn: answering(() => jsonResponse(body)) });
const withItem = (changes: Record<string, unknown>) => ({ datasets: [{ ...makeDataset(), ...changes }] });
const without = (key: keyof Dataset) => {
  const item: Partial<Dataset> = makeDataset();
  delete item[key];
  return { datasets: [item] };
};

const UNFETCHED = { fetched: false, retrieved_at: null, record_count: null, quality: null } as const;

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  const error: unknown = await promise.catch((caught: unknown) => caught);
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

describe("getDatasets", () => {
  it("정해진 주소로 묻고 응답을 그대로 돌려준다", async () => {
    const body = { datasets: makeDatasets() };
    const fetchFn = answering(() => jsonResponse(body));

    await expect(getDatasets({ fetchFn })).resolves.toEqual(body);
    expect(fetchFn).toHaveBeenCalledExactlyOnceWith("/api/v1/datasets", expect.objectContaining({ method: "GET" }));
  });

  it("빈 목록은 그대로 빈 목록이다", async () => {
    await expect(read({ datasets: [] })).resolves.toEqual({ datasets: [] });
  });

  // docs/API.md 1장: 카탈로그에 적지 않은 값과 수집 기록의 problem
  it.each(["source_url", "license", "attribution", "valid_time", "crs", "geometry_type", "spatial_resolution", "processing_crs", "position_error", "notes", "problem"])(
    "%s은(는) null이어도 된다",
    async (key) => {
      await expect(read(withItem({ [key]: null }))).resolves.toBeTruthy();
    },
  );

  it("받지 않은 자료는 받은 시각·건수·검사가 모두 null이다", async () => {
    await expect(read(withItem(UNFETCHED))).resolves.toBeTruthy();
    await expect(read(withItem({ ...UNFETCHED, problem: "수집 기록을 쓸 수 없습니다." }))).resolves.toBeTruthy();
  });

  it.each([
    ["받았는데 받은 시각이 없다", { retrieved_at: null }, "datasets[0].retrieved_at"],
    ["받았는데 건수가 없다", { record_count: null }, "datasets[0].record_count"],
    ["받았는데 검사가 없다", { quality: null }, "datasets[0].quality"],
    ["받지 않았는데 건수가 있다", { ...UNFETCHED, record_count: 3 }, "datasets[0].record_count"],
  ])("%s: 형식 오류다", async (_, changes, path) => {
    expect((await failure(read(withItem(changes)))).path).toBe(path);
  });

  it.each([
    ["title", { title: null }],
    ["source_org", { source_org: 3 }],
    ["record_unit", { record_unit: "" }],
    ["source_url", { source_url: "javascript:alert(1)" }],
    ["license_status", { license_status: "maybe" }],
    ["data_status", { data_status: "fake" }],
    ["sensitive_level", { sensitive_level: "secret" }],
    ["attribution", { attribution: "출처" }],
    ["fetched", { fetched: "yes" }],
    ["retrieved_at", { retrieved_at: "언젠가" }],
    ["record_count", { record_count: "12" }],
    ["spatial_extent", { spatial_extent: "" }],
    ["processing_crs", { processing_crs: 5179 }],
    ["processing", { processing: null }],
    ["position_error", { position_error: 6 }],
    ["in_analysis", { in_analysis: "true" }],
    ["purpose", { purpose: "" }],
    ["exclusion_reason", { in_analysis: false, exclusion_reason: "" }],
  ])("%s의 값이 틀리면 그 위치를 알린다", async (key, changes) => {
    expect((await failure(read(withItem(changes)))).path).toBe(`datasets[0].${key}`);
  });

  it.each(["dataset_id", "title", "license_status", "record_unit", "spatial_extent", "processing_crs", "processing", "position_error", "in_analysis", "purpose", "exclusion_reason", "notes", "fetched", "quality", "problem"] as const)(
    "%s 항목이 빠지면 형식 오류다",
    async (key) => {
      expect((await failure(read(without(key)))).kind).toBe("format");
    },
  );

  it("쓰지 않는 자료는 까닭이 있으면 받는다", async () => {
    await expect(read(withItem({ in_analysis: false, exclusion_reason: "시험용 까닭" }))).resolves.toBeTruthy();
  });

  it.each([
    ["쓰는 자료에 까닭이 있다", { in_analysis: true, exclusion_reason: "시험용 까닭" }],
    ["쓰지 않는 자료에 까닭이 없다", { in_analysis: false, exclusion_reason: null }],
  ])("%s: 형식 오류다", async (_, changes) => {
    expect((await failure(read(withItem(changes)))).path).toBe("datasets[0].exclusion_reason");
  });

  it.each([
    ["검사 결과", { quality: qualityOf([makeQualityCheck({ status: "ok" as never })]) }, "quality.checks[0].status"],
    ["검사 설명", { quality: qualityOf([makeQualityCheck({ message: null as never })]) }, "quality.checks[0].message"],
    ["문제 항목", { quality: qualityOf([makeQualityCheck({ items: [1] as never })]) }, "quality.checks[0].items[0]"],
    ["검사 건수", { quality: { checks: [], summary: { pass: 0, warn: 0 } } }, "quality.summary.fail"],
  ])("%s가 틀리면 형식 오류다", async (_, changes, path) => {
    expect((await failure(read(withItem(changes)))).path).toBe(`datasets[0].${path}`);
  });

  // `value`와 `expected`는 검사마다 형식이 다르다(숫자, 문장, 객체, null).
  it("기대값과 잰 값은 형식을 가리지 않고 그대로 받는다", async () => {
    const checks = [
      makeQualityCheck({ expected: 0, value: null }),
      makeQualityCheck({ expected: { sheet_a: [9364, 7224] }, value: { sheet_a: [9364, 7224] } }),
      makeQualityCheck({ expected: null, value: ["형산강"] }),
    ];
    const response = await read(withItem({ quality: qualityOf(checks) }));
    expect(response.datasets[0]?.quality?.checks.map((check) => check.expected)).toEqual([0, { sheet_a: [9364, 7224] }, null]);
  });

  it("문서에 없는 항목이 더 있어도 받는다", async () => {
    await expect(read({ datasets: [{ ...makeDataset(), extra: 1 }], extra: 2 })).resolves.toBeTruthy();
  });

  it.each([
    ["이 주소를 모르는 서버의 404", () => jsonResponse({ error: { code: "not_found", message: "없음", details: null } }, { status: 404 })],
    ["화면 파일만 올린 서버의 HTML", () => new Response("<!DOCTYPE html>", { status: 200, headers: { "Content-Type": "text/html" } })],
  ])("%s는 빈 목록이 아니라 오류다", async (_, response) => {
    await failure(getDatasets({ fetchFn: answering(response) }));
  });

  it("카탈로그를 읽을 수 없으면 서버의 문장으로 알린다", async () => {
    const body = { error: { code: "catalog_unavailable", message: "데이터 카탈로그를 읽을 수 없습니다.", details: null } };
    const error = await failure(getDatasets({ fetchFn: answering(() => jsonResponse(body, { status: 500 })) }));

    expect(error).toMatchObject({ kind: "server", code: "catalog_unavailable", message: "데이터 카탈로그를 읽을 수 없습니다." });
  });
});
