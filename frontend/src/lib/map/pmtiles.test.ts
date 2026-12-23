import { Protocol } from "pmtiles";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createPmtilesHandler, pmtilesUrl, registerPmtiles } from "@/lib/map/pmtiles";

const ARCHIVE = "http://localhost:3000/tiles/grid.pmtiles?v=abc";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("pmtilesUrl", () => {
  it("분석 정보의 상대 주소를 그대로 두고 화면의 주소를 붙인다", () => {
    expect(pmtilesUrl("/tiles/grid.pmtiles?v=abc", "http://localhost:3000")).toBe(`pmtiles://${ARCHIVE}`);
  });
});

describe("createPmtilesHandler", () => {
  it.each([
    ["타일 정보", { url: `pmtiles://${ARCHIVE}`, type: "json" as const }],
    ["타일", { url: `pmtiles://${ARCHIVE}/9/1/2`, type: "arrayBuffer" as const }],
  ])("%s 요청이 실패하면 다음 요청에서 서버에 다시 묻는다(실패를 기억하지 않는다)", async (_name, request) => {
    const fetchMock = vi.fn(async () => {
      throw new TypeError("연결 실패");
    });
    vi.stubGlobal("fetch", fetchMock);
    const handler = createPmtilesHandler();

    await expect(handler(request, new AbortController())).rejects.toThrow("연결 실패");
    await expect(handler(request, new AbortController())).rejects.toThrow("연결 실패");

    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("취소한 요청은 파일 정보를 버리지 않는다", async () => {
    const protocol = new Protocol();
    const controller = new AbortController();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_url: string, init: RequestInit) => {
        controller.abort();
        init.signal?.throwIfAborted();
        throw new DOMException("취소", "AbortError");
      }),
    );
    const handler = createPmtilesHandler(protocol);

    await expect(
      handler({ url: `pmtiles://${ARCHIVE}/9/1/2`, type: "arrayBuffer" }, controller),
    ).rejects.toThrow();

    expect(protocol.tiles.has(ARCHIVE)).toBe(true);
  });
});

describe("registerPmtiles", () => {
  it("지도 모듈에 pmtiles 주소 처리를 한 번만 등록한다", () => {
    const addProtocol = vi.fn();
    const maplibre = { addProtocol };
    registerPmtiles(maplibre);
    registerPmtiles(maplibre);
    expect(addProtocol).toHaveBeenCalledExactlyOnceWith("pmtiles", expect.any(Function));
  });
});
