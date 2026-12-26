import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { getAddressSummary, type AddressSummary } from "@/lib/api/address-summary";
import { makeAddressSummary } from "@/lib/info/testing";
import { jsonResponse } from "@/test-utils/fetch";

const summary = makeAddressSummary();

const answering = (response: () => Response) => vi.fn<typeof fetch>(async () => response());
const html = (status: number) => () =>
  new Response("<!DOCTYPE html><html><body>화면</body></html>", { status, headers: { "Content-Type": "text/html" } });

async function failure(response: () => Response): Promise<ApiError> {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const error: unknown = await getAddressSummary({ fetchFn: answering(response) }).catch((caught: unknown) => caught);
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

describe("getAddressSummary", () => {
  it("요약을 그대로 돌려주고, 정해진 주소로 묻는다", async () => {
    const body = { available: true, result: summary };
    const fetchFn = answering(() => jsonResponse(body));
    await expect(getAddressSummary({ fetchFn })).resolves.toEqual(body);
    expect(fetchFn).toHaveBeenCalledExactlyOnceWith("/api/v1/addresses", expect.objectContaining({ method: "GET" }));
  });

  it("공식 파일을 쓴 요약과 모르는 기준일(null)을 받는다", async () => {
    const body = {
      available: true,
      result: { ...summary, official: { matched: 10, withheld: 1, unmatched: 2, sha256: "0".repeat(64) } },
    };
    await expect(getAddressSummary({ fetchFn: answering(() => jsonResponse(body)) })).resolves.toEqual(body);
    expect(summary.sources.some((source) => source.valid_time === null)).toBe(true);
  });

  it("시험에 든 수가 0인 줄의 비율과 중앙값은 null로 받는다", async () => {
    const checks = {
      hidden: { trials: 500, bands: [{ within_m: 150, count: 0, inside_percent: null }] },
      independent: { count: 0, groups: [{ source: "estimate", within_m: 150, count: 0, inside_count: 0, median_m: null }] },
    };
    const body = { available: true, result: { ...summary, checks } };
    await expect(getAddressSummary({ fetchFn: answering(() => jsonResponse(body)) })).resolves.toEqual(body);
  });

  it("만들지 않았으면 없음을 돌려준다", async () => {
    const body = { available: false, result: null };
    await expect(getAddressSummary({ fetchFn: answering(() => jsonResponse(body)) })).resolves.toEqual(body);
  });

  it.each([
    ["이 주소를 모르는 서버의 404(JSON)", () => jsonResponse({ error: { code: "not_found", message: "없음", details: null } }, { status: 404 })],
    ["화면 파일만 올린 서버의 404(HTML)", html(404)],
    ["화면 파일만 올린 서버의 200(HTML)", html(200)],
  ])("%s는 콘솔에 남기지 않고 없음으로 본다", async (_, response) => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(getAddressSummary({ fetchFn: answering(response) })).resolves.toEqual({ available: false, result: null });
    expect(error).not.toHaveBeenCalled();
  });

  it("주소 자료가 깨졌으면(503) 서버의 문장으로 알린다", async () => {
    const error = await failure(() =>
      jsonResponse({ error: { code: "data_not_ready", message: "주소 자료를 쓸 수 없습니다.", details: null } }, { status: 503 }),
    );
    expect(error).toMatchObject({ kind: "server", status: 503, code: "data_not_ready" });
  });

  it("연결하지 못하면 연결 오류다", async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => {
      throw new TypeError("연결할 수 없음");
    });
    await expect(getAddressSummary({ fetchFn })).rejects.toMatchObject({ kind: "network" });
  });

  const place = summary.places[0]!;
  const group = summary.checks.independent.groups[0]!;
  const source = summary.sources[0]!;
  const changed = (result: Partial<Record<keyof AddressSummary, unknown>>) => ({
    available: true,
    result: { ...summary, ...result },
  });

  it.each<[string, unknown]>([
    ["있다는데 요약이 없다", { available: true, result: null }],
    ["없다는데 요약이 있다", { available: false, result: summary }],
    ["available이 없다", { result: summary }],
    ["모르는 형식 번호다", changed({ schema_version: 2 })],
    ["만든 날짜가 날짜가 아니다", changed({ created_at: "어제" })],
    ["근거가 여섯 줄이 아니다", changed({ places: summary.places.slice(1) })],
    ["모르는 근거다", changed({ places: [{ ...place, source: "guess" }, ...summary.places.slice(1)] })],
    ["거리가 문자열이다", changed({ places: [{ ...place, within_m: "100" }, ...summary.places.slice(1)] })],
    ["숨긴 시험이 없다", changed({ checks: { independent: summary.checks.independent } })],
    ["견준 결과의 안에 든 수가 없다", changed({ checks: { ...summary.checks, independent: { count: 1, groups: [{ ...group, inside_count: undefined }] } } })],
    ["출처 표기가 문장 하나다", changed({ sources: [{ ...source, attribution: "시험" }] })],
    ["한계 문장이 빠졌다", changed({ notes: undefined })],
    ["공식 파일의 항목이 빠졌다", changed({ official: { matched: 1 } })],
  ])("%s: 형식 오류", async (_, body) => {
    await expect(failure(() => jsonResponse(body))).resolves.toMatchObject({ kind: "format" });
  });
});
