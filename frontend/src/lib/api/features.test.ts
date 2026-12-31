import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { getFeatures, type Features } from "@/lib/api/features";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const ROUTE = "/api/v1/features";
const NEW_MISSING = {
  timeline: "missing",
  terrain: "missing",
  literature: "missing",
  laws: "missing",
  workflow: "missing",
  runs: "missing",
} as const;
const ALL_MISSING: Features = { georef: "missing", graph: "missing", oldmap: "missing", embedding: "missing", ...NEW_MISSING };

describe("후속 기능의 상태 받기", () => {
  it("받은 상태를 그대로 돌려준다", async () => {
    const body: Features = {
      georef: "available",
      graph: "missing",
      oldmap: "broken",
      embedding: "available",
      timeline: "available",
      terrain: "broken",
      literature: "missing",
      laws: "available",
      workflow: "broken",
      runs: "available",
    };
    stubFetch({ [ROUTE]: () => jsonResponse(body) });
    await expect(getFeatures()).resolves.toEqual(body);
  });

  it("새 이름을 모르는 옛 서버의 응답(네 개)은 새 이름 여섯을 missing으로 본다", async () => {
    const body = { georef: "available", graph: "missing", oldmap: "broken", embedding: "available" };
    stubFetch({ [ROUTE]: () => jsonResponse(body) });
    await expect(getFeatures()).resolves.toEqual({ ...body, ...NEW_MISSING });
  });

  it("어느 열쇠든 없으면 missing이고 모르는 열쇠는 버린다", async () => {
    stubFetch({ [ROUTE]: () => jsonResponse({ georef: "missing", oldmap: "broken", unknown: "available" }) });
    await expect(getFeatures()).resolves.toEqual({ ...ALL_MISSING, oldmap: "broken" });
  });

  it("이 주소를 모르는 서버(404, HTML)면 모두 missing이다", async () => {
    stubFetch({ [ROUTE]: () => jsonResponse({}, { status: 404 }) });
    await expect(getFeatures()).resolves.toEqual(ALL_MISSING);

    stubFetch({ [ROUTE]: () => new Response("<!doctype html>", { status: 200 }) });
    await expect(getFeatures()).resolves.toEqual(ALL_MISSING);
  });

  it("값이 셋 가운데 하나가 아니면 형식 오류다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    stubFetch({ [ROUTE]: () => jsonResponse({ georef: "yes", graph: "missing", oldmap: "broken", embedding: "missing" }) });
    await expect(getFeatures()).rejects.toMatchObject({ kind: "format", path: "georef" });

    stubFetch({ [ROUTE]: () => jsonResponse({ georef: "missing", runs: null }) });
    await expect(getFeatures()).rejects.toMatchObject({ kind: "format", path: "runs" });
  });

  it("서버 오류는 감추지 않는다", async () => {
    stubFetch({ [ROUTE]: () => jsonResponse({}, { status: 500 }) });
    await expect(getFeatures()).rejects.toBeInstanceOf(ApiError);
  });
});
