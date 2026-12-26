import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { getFeatures } from "@/lib/api/features";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const ROUTE = "/api/v1/features";

describe("후속 기능의 상태 받기", () => {
  it("네 기능의 상태를 그대로 돌려준다", async () => {
    const body = { georef: "available", graph: "missing", oldmap: "broken", embedding: "available" };
    stubFetch({ [ROUTE]: () => jsonResponse(body) });
    await expect(getFeatures()).resolves.toEqual(body);
  });

  it("이 주소를 모르는 서버(404, HTML)면 넷 다 missing이다", async () => {
    const missing = { georef: "missing", graph: "missing", oldmap: "missing", embedding: "missing" };
    stubFetch({ [ROUTE]: () => jsonResponse({}, { status: 404 }) });
    await expect(getFeatures()).resolves.toEqual(missing);

    stubFetch({ [ROUTE]: () => new Response("<!doctype html>", { status: 200 }) });
    await expect(getFeatures()).resolves.toEqual(missing);
  });

  it("값이 셋 가운데 하나가 아니거나 빠지면 형식 오류다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    stubFetch({ [ROUTE]: () => jsonResponse({ georef: "yes", graph: "missing", oldmap: "broken", embedding: "missing" }) });
    await expect(getFeatures()).rejects.toMatchObject({ kind: "format", path: "georef" });

    stubFetch({ [ROUTE]: () => jsonResponse({ georef: "missing", oldmap: "broken", embedding: "missing" }) });
    await expect(getFeatures()).rejects.toMatchObject({ kind: "format", path: "graph" });
  });

  it("서버 오류는 감추지 않는다", async () => {
    stubFetch({ [ROUTE]: () => jsonResponse({}, { status: 500 }) });
    await expect(getFeatures()).rejects.toBeInstanceOf(ApiError);
  });
});
