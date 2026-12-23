import { beforeEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { cancelHistoryMapLoad, loadHistoryMap } from "./loader";
import { historyMessages } from "./messages.ko";
import { initialHistoryState, useHistoryStore } from "./store";
import { makeHistoryMap } from "./testing";

const load = () => useHistoryStore.getState().load;
const available = () => jsonResponse({ available: true, map: makeHistoryMap() });
const broken = () =>
  jsonResponse({ error: { code: "data_not_ready", message: "과거 지도 파일을 사용할 수 없습니다.", details: null } }, { status: 503 });

beforeEach(() => {
  useHistoryStore.setState(initialHistoryState);
});

describe("loadHistoryMap", () => {
  it("받은 지도를 담고, 다시 부르면 또 받지 않는다", async () => {
    const fetchMock = stubFetch({ "/api/v1/history-map": available });
    const pending = loadHistoryMap();
    expect(load()).toEqual({ status: "loading" });
    await pending;
    expect(load()).toEqual({ status: "ready", map: makeHistoryMap() });

    await loadHistoryMap();
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("만들지 않았으면 없음이 된다", async () => {
    stubFetch({ "/api/v1/history-map": () => jsonResponse({ available: false, map: null }) });
    await loadHistoryMap();
    expect(load()).toEqual({ status: "absent" });
  });

  it("오류를 담고, 다시 시도하는 동안에는 알림을 그대로 둔다", async () => {
    const fetchMock = stubFetch({ "/api/v1/history-map": broken });
    await loadHistoryMap();
    const failed = { status: "error", message: "과거 지도 파일을 사용할 수 없습니다.", retrying: false };
    expect(load()).toEqual(failed);

    fetchMock.mockImplementation(async () => available());
    const pending = loadHistoryMap();
    expect(load()).toEqual({ ...failed, retrying: true });
    await pending;
    expect(load().status).toBe("ready");
  });

  it("예상하지 못한 오류는 콘솔에 남기고 정해 둔 문장으로 알린다", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    stubFetch({ "/api/v1/history-map": available });
    // 저장소에 담는 데 실패한 것처럼 꾸민다.
    const unsubscribe = useHistoryStore.subscribe((state) => {
      if (state.load.status === "ready") throw new Error("담지 못함");
    });
    await loadHistoryMap();
    unsubscribe();
    expect(load()).toEqual({ status: "error", message: historyMessages.loadFailed, retrying: false });
    expect(error).toHaveBeenCalledOnce();
  });

  it("취소하면 아무것도 담지 않는다", async () => {
    stubFetch({ "/api/v1/history-map": available });
    const pending = loadHistoryMap();
    cancelHistoryMapLoad();
    await pending;
    expect(load()).toEqual({ status: "loading" });
  });
});
