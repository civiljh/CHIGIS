import { describe, expect, it, vi } from "vitest";
import { makeAlternativeAnalysis, makeCell } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { analyzeAlternative } from "./alternatives";
import { ApiError } from "./errors";
import type { AlternativeRequest } from "./types";

const request: AlternativeRequest = {
  name: "시험 대안 1",
  buffer_m: 500,
  zones: [
    { name: "시험 구역 1", geometry: makeCell().polygon, conditions: { development_type: "housing" } },
    { name: "시험 구역 2", geometry: makeCell().polygon, conditions: { development_type: "road" } },
  ],
};

const serve = (body: unknown, init?: ResponseInit) =>
  stubFetch({ "/api/v1/alternatives/analyze": () => jsonResponse(body, init) });

/** `a.b[0].c` 자리의 값을 바꾼 사본. `undefined`면 지운다. */
function broken(path: string, value: unknown): unknown {
  const copy = structuredClone(makeAlternativeAnalysis()) as unknown as Record<string, unknown>;
  const steps = path.replaceAll("[", ".").replaceAll("]", "").split(".");
  const last = steps.pop()!;
  const holder = steps.reduce((node, step) => node[step] as Record<string, unknown>, copy);
  if (value === undefined) delete holder[last];
  else holder[last] = value;
  return copy;
}

describe("POST /api/v1/alternatives/analyze", () => {
  it("대안을 JSON 본문으로 보내고 확인한 결과를 돌려준다", async () => {
    const fetchMock = serve(makeAlternativeAnalysis());

    await expect(analyzeAlternative(request)).resolves.toEqual(makeAlternativeAnalysis());

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/alternatives/analyze");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual(request);
    expect(init.headers).toMatchObject({ "Accept-Language": "ko", "Content-Type": "application/json" });
  });

  it("영어 응답과 구역이 하나인 대안도 받는다", async () => {
    serve(makeAlternativeAnalysis({}, { language: "en" }));
    await expect(analyzeAlternative(request)).resolves.toBeTruthy();
    serve(makeAlternativeAnalysis({}, { zoneNames: ["시험 구역 1"] }));
    await expect(analyzeAlternative(request)).resolves.toBeTruthy();
  });

  // 수 자리에는 글자를, 글자 자리에는 수를 넣는다.
  it.each([
    ["alternative.area_m2", "틀림"],
    ["alternative.sum_area_m2", "틀림"],
    ["alternative.overlap_area_m2", "틀림"],
    ["inside.risk.classes[0].percent", "틀림"],
    ["surroundings.buffer_m", "틀림"],
    ["heritage.overlaps[0].overlap_area_m2", "틀림"],
    ["heritage.nearest.distance_m", "틀림"],
    ["impact.zones_assumed", "틀림"],
    ["impact.excavation_volume_m3", "틀림"],
    ["impact.zones_without_depth", "틀림"],
    ["impact.excavation_in_high_risk_m2.min", "틀림"],
    ["opinion.key", 98765],
    ["opinion.zone_indexes[0]", "틀림"],
    ["checks[0].status", "틀림"],
    ["zones[0].high_risk_percent", "틀림"],
    ["zones[1].impact.conditions.development_type", "틀림"],
    ["warnings[0].code", 98765],
    ["law_checked_on", "틀림"],
    ["source_ids[0]", 98765],
  ])("%s가 문서와 다르면 형식 오류다", async (path, wrong) => {
    serve(broken(path, wrong));
    const logged = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(analyzeAlternative(request)).rejects.toMatchObject({ kind: "format", path });
    // 콘솔에는 위치만 남긴다.
    expect(logged.mock.calls.join(" ")).not.toContain(String(wrong));
  });

  it.each([
    ["zones[1].index", broken("zones[1].index", 0), "zones[1].index"],
    ["zone_count", broken("alternative.zone_count", 3), "zones"],
    ["의견의 구역 번호", broken("opinion.zone_indexes", [2]), "opinion.zone_indexes[0]"],
    ["의견의 구역 번호(정수)", broken("opinion.zone_indexes", [0.5]), "opinion.zone_indexes[0]"],
  ])("%s가 구역 목록과 맞지 않으면 형식 오류다", async (_, body, path) => {
    serve(body);
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(analyzeAlternative(request)).rejects.toMatchObject({ kind: "format", path });
  });

  it("422의 문장과 details를 그대로 둔다", async () => {
    serve(
      {
        error: {
          code: "invalid_geometry",
          message: "시험용: 구역의 모양이 올바르지 않습니다.",
          details: { reason: "시험용: 선이 서로 교차합니다.", zone_index: 1 },
        },
      },
      { status: 422 },
    );
    const error = await analyzeAlternative(request).catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      kind: "server",
      status: 422,
      code: "invalid_geometry",
      message: "시험용: 구역의 모양이 올바르지 않습니다.",
      details: { reason: "시험용: 선이 서로 교차합니다.", zone_index: 1 },
    });
  });

  it("60초까지 기다린다", async () => {
    vi.useFakeTimers();
    try {
      vi.stubGlobal(
        "fetch",
        vi.fn((_: string, init: RequestInit) =>
          new Promise<Response>((_resolve, reject) => {
            init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
          }),
        ),
      );
      let failed: unknown;
      void analyzeAlternative(request).catch((error: unknown) => (failed = error));
      await vi.advanceTimersByTimeAsync(59_000);
      expect(failed).toBeUndefined();
      await vi.advanceTimersByTimeAsync(2_000);
      expect(failed).toMatchObject({ kind: "timeout" });
    } finally {
      vi.useRealTimers();
    }
  });
});
