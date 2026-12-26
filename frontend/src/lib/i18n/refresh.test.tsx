/** 언어를 바꾸면 요청의 언어가 바뀌고, 보이는 서버 자료를 조용히 다시 받는다. */
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, getMeta } from "@/lib/api";
import { apiMessages } from "@/lib/api/messages";
import { loadMeta, refreshMeta } from "@/lib/meta-loader";
import { useRequest } from "@/lib/quality/use-request";
import { refreshSelection, selectCell } from "@/lib/selection";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeCell, makeMeta } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { setLanguage } from "./language";

const acceptLanguages = (fetchMock: ReturnType<typeof vi.fn>): (string | null)[] =>
  fetchMock.mock.calls.map(([, init]) => new Headers((init as RequestInit).headers).get("accept-language"));

const down = () => Promise.reject(new TypeError("연결할 수 없음"));

afterEach(() => {
  vi.unstubAllGlobals();
  useMapStore.setState(initialMapState);
});

describe("요청의 언어", () => {
  it("모든 요청에 화면의 언어를 Accept-Language로 싣는다", async () => {
    const fetchMock = stubFetch({ "/api/v1/meta": () => jsonResponse(makeMeta()) });

    await getMeta();
    setLanguage("en");
    await getMeta();

    expect(acceptLanguages(fetchMock)).toEqual(["ko", "en"]);
  });

  it("화면이 만든 오류 문장은 읽는 순간의 언어다", async () => {
    stubFetch({});
    const error = await getMeta().catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe(apiMessages.network);
    setLanguage("en");
    expect((error as ApiError).message).toBe(apiMessages.network);
  });
});

describe("언어를 바꾼 뒤 다시 받기", () => {
  it("분석 정보는 받는 동안 앞의 것을 두고, 받으면 바꾸고, 받지 못하면 그대로 둔다", async () => {
    const korean = makeMeta();
    const english = makeMeta({ study_area: { ...korean.study_area, name: "Gyeongju" } });
    stubFetch({ "/api/v1/meta": () => jsonResponse(korean) });
    await loadMeta();

    setLanguage("en");
    const fetchMock = stubFetch({ "/api/v1/meta": () => jsonResponse(english) });
    const refreshed = refreshMeta();
    expect(useMapStore.getState().metaState).toMatchObject({ status: "ready", meta: korean });
    await refreshed;
    expect(useMapStore.getState().metaState).toMatchObject({ status: "ready", meta: english });
    expect(acceptLanguages(fetchMock)).toEqual(["en"]);

    // 같은 언어면 다시 받지 않는다.
    await refreshMeta();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    setLanguage("ko");
    stubFetch({ "/api/v1/meta": down });
    await refreshMeta();
    expect(useMapStore.getState().metaState).toMatchObject({ status: "ready", meta: english });
  });

  it("고른 격자를 다시 받고, 패널은 열거나 닫지 않는다", async () => {
    const cell = makeCell();
    stubFetch({ "/api/v1/cells": () => jsonResponse(cell) });
    await selectCell(cell.cell_id);
    useMapStore.getState().closePanel("cell");
    const panels = useMapStore.getState().panels;

    setLanguage("en");
    const english = makeCell({ risk: { ...cell.risk, label: "High" } });
    const fetchMock = stubFetch({ "/api/v1/cells": () => jsonResponse(english) });
    await refreshSelection();

    expect(useMapStore.getState().selection).toMatchObject({ status: "ready", cell: english });
    expect(useMapStore.getState().panels).toBe(panels);
    expect(acceptLanguages(fetchMock)).toEqual(["en"]);
  });

  it("격자를 받지 못한 알림은 새 언어로 다시 받아 바꾼다", async () => {
    stubFetch({});
    await selectCell("100m_E1_N1");
    expect(useMapStore.getState().selection).toMatchObject({ status: "error", message: apiMessages.network });

    setLanguage("en");
    stubFetch({
      "/api/v1/cells": () =>
        jsonResponse({ error: { code: "water_cell", message: "This cell is water.", details: null } }, { status: 404 }),
    });
    await refreshSelection();
    expect(useMapStore.getState().selection).toMatchObject({ status: "notice", message: "This cell is water." });
  });

  it("useRequest는 앞의 자료를 두고 다시 받으며, 받지 못해도 둔다", async () => {
    const korean = makeMeta();
    stubFetch({ "/api/v1/meta": () => jsonResponse(korean) });
    const { result } = renderHook(() => useRequest(getMeta));
    await waitFor(() => expect(result.current.state.status).toBe("ready"));

    const fetchMock = stubFetch({ "/api/v1/meta": down });
    act(() => setLanguage("en"));
    expect(result.current.state).toMatchObject({ status: "ready" });
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(result.current.state).toMatchObject({ status: "ready", data: korean });

    const english = makeMeta({ study_area: { ...korean.study_area, name: "Gyeongju" } });
    stubFetch({ "/api/v1/meta": () => jsonResponse(english) });
    act(() => setLanguage("ko"));
    await waitFor(() => expect(result.current.state).toMatchObject({ status: "ready", data: english }));
  });
});
