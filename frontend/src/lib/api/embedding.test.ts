import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { getEmbedding, type EmbeddingResult } from "@/lib/api/embedding";
import { makeEmbeddingResult } from "@/lib/embedding/testing";
import { jsonResponse } from "@/test-utils/fetch";

const result = makeEmbeddingResult();

const answering = (response: () => Response) => vi.fn<typeof fetch>(async () => response());
const html = (status: number) => () =>
  new Response("<!DOCTYPE html><html><body>화면</body></html>", { status, headers: { "Content-Type": "text/html" } });

async function failure(response: () => Response): Promise<ApiError> {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const error: unknown = await getEmbedding({ fetchFn: answering(response) }).catch((caught: unknown) => caught);
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

describe("getEmbedding", () => {
  it("결과를 그대로 돌려주고, 정해진 주소로 묻는다", async () => {
    const body = { available: true, result };
    const fetchFn = answering(() => jsonResponse(body));
    await expect(getEmbedding({ fetchFn })).resolves.toEqual(body);
    expect(fetchFn).toHaveBeenCalledExactlyOnceWith("/api/v1/embedding", expect.objectContaining({ method: "GET" }));
  });

  it("만들지 않았으면 없음을 돌려준다", async () => {
    const body = { available: false, result: null };
    await expect(getEmbedding({ fetchFn: answering(() => jsonResponse(body)) })).resolves.toEqual(body);
  });

  it.each([
    ["이 주소를 모르는 서버의 404(JSON)", () => jsonResponse({ error: { code: "not_found", message: "없음", details: null } }, { status: 404 })],
    ["화면 파일만 올린 서버의 404(HTML)", html(404)],
    ["화면 파일만 올린 서버의 200(HTML)", html(200)],
  ])("%s는 콘솔에 남기지 않고 없음으로 본다", async (_, response) => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(getEmbedding({ fetchFn: answering(response) })).resolves.toEqual({ available: false, result: null });
    expect(error).not.toHaveBeenCalled();
  });

  it("결과 파일을 쓸 수 없으면(503) 서버의 문장으로 알린다", async () => {
    const error = await failure(() =>
      jsonResponse({ error: { code: "data_not_ready", message: "다시 만드세요.", details: null } }, { status: 503 }),
    );
    expect(error).toMatchObject({ kind: "server", status: 503, code: "data_not_ready", message: "다시 만드세요." });
  });

  it("연결하지 못하면 연결 오류다", async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => {
      throw new TypeError("연결할 수 없음");
    });
    await expect(getEmbedding({ fetchFn })).rejects.toMatchObject({ kind: "network" });
  });

  const changed = (change: Partial<Record<keyof EmbeddingResult, unknown>>) => ({
    available: true,
    result: { ...result, ...change },
  });
  const [current, ring, own] = result.models;
  const [zero, oneKm] = result.by_buffer;

  it.each<[string, unknown, string]>([
    ["결과가 있다면서 없음", { available: true, result: null }, "result"],
    ["없다면서 결과가 있음", { available: false, result }, "result"],
    ["스키마 번호", changed({ schema_version: 2 }), "result.schema_version"],
    ["분석 ID가 빠짐", changed({ analysis_id: undefined }), "result.analysis_id"],
    ["유산 수가 글", changed({ site_count: "232" }), "result.site_count"],
    ["범위 비율이 빠짐", changed({ interval_percent: null }), "result.interval_percent"],
    ["꾸러미 판이 수", changed({ package_versions: { numpy: 2 } }), "result.package_versions.numpy"],
    ["출처의 주소가 웹 주소가 아님", changed({ source: { ...result.source, source_url: "javascript:alert(1)" } }), "result.source.source_url"],
    ["출처 표기가 글", changed({ source: { ...result.source, attribution: "Google" } }), "result.source.attribution"],
    ["특징 요약이 빠짐", changed({ features: { ...result.features, cells: undefined } }), "result.features.cells"],
    ["방법이 하나 빠짐", changed({ models: [current, ring] }), "result.models"],
    ["방법이 겹침", changed({ models: [current, ring, ring] }), "result.models"],
    ["판정 여부가 글", changed({ models: [current, { ...ring, judged: "yes" }, own] }), "result.models[1].judged"],
    ["설정이 목록", changed({ models: [current, ring, { ...own, settings: [] }] }), "result.models[2].settings"],
    [
      "참고 방법의 비율이 빠짐",
      changed({ by_buffer: [zero, { ...oneKm, full: { ...oneKm!.full, own: [{ area_percent: 15 }] } }] }),
      "result.by_buffer[1].full.own[0].site_percent",
    ],
    [
      "환경 요소만의 차이가 빠짐",
      changed({ by_buffer: [{ ...zero, differences: { full: zero!.differences.full } }] }),
      "result.by_buffer[0].differences.environment_only",
    ],
    [
      "판정 모델이 둘레 값이 아님",
      changed({ adoption: { ...result.adoption, models: [{ key: "own", met: false, reasons: [] }] } }),
      "result.adoption.models[0].key",
    ],
    [
      "참고 까닭이 빠짐",
      changed({ adoption: { ...result.adoption, not_applied: [] } }),
      "result.adoption.not_applied",
    ],
    ["결과 문장이 글이 아님", changed({ findings: [1] }), "result.findings[0]"],
    ["주의할 점이 빠짐", changed({ caveats: undefined }), "result.caveats"],
  ])("%s: 형식 오류이며 위치를 남긴다", async (_, body, path) => {
    const error = await failure(() => jsonResponse(body));
    expect(error).toMatchObject({ kind: "format", path });
  });
});
