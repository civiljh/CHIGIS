import { StrictMode } from "react";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MapView } from "@/components/map-view";
import { MARK_LAYER_IDS, MARK_SOURCE_ID } from "@/lib/address/mark-layer";
import { useAddressStore } from "@/lib/address/store";
import { makeMatch } from "@/lib/address/testing";
import { STUDY_AREA_BOUNDS } from "@/lib/map/config";
import { createBlankStyle } from "@/lib/map/basemap-style";
import { messages } from "@/lib/messages";
import { clearSelection } from "@/lib/selection";
import { initialMapState, useMapStore } from "@/lib/store";
import { FakeMap, addProtocol, setWorkerUrl } from "@/test-utils/fake-maplibre";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { makeCell } from "@/test-utils/api-fixtures";

vi.mock("maplibre-gl", async () => {
  const fake = await import("@/test-utils/fake-maplibre");
  return {
    Map: fake.FakeMap,
    NavigationControl: fake.FakeNavigationControl,
    ScaleControl: fake.FakeScaleControl,
    setWorkerUrl: fake.setWorkerUrl,
    addProtocol: fake.addProtocol,
  };
});

const STYLE = { version: 8, sources: {}, layers: [{ id: "bg", type: "background" }] };
const STYLE_ROUTE = "styles/positron";

function mapState(): string | null {
  return document.querySelector("[data-map-state]")?.getAttribute("data-map-state") ?? null;
}

async function waitForMap(): Promise<FakeMap> {
  await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
  return FakeMap.last;
}

/** 스타일이 올라오고 지도가 한가해진 상황 */
function settle(map: FakeMap): void {
  act(() => {
    map.emit("style.load");
    map.emit("idle");
  });
}

beforeEach(() => {
  FakeMap.reset();
  setWorkerUrl.mockClear();
  useMapStore.setState(initialMapState);
});

describe("지도 화면", () => {
  it("지도를 만들기 전에 워커 주소를 알린다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    const instancesWhenCalled: number[] = [];
    setWorkerUrl.mockImplementation(() => {
      instancesWhenCalled.push(FakeMap.instances.length);
    });

    render(<MapView />);
    await waitForMap();

    expect(setWorkerUrl).toHaveBeenCalledTimes(1);
    expect(setWorkerUrl.mock.calls[0]?.[0]).toMatch(/maplibre-gl-worker\.mjs$/);
    expect(addProtocol).toHaveBeenCalledWith("pmtiles", expect.any(Function));
    expect(instancesWhenCalled).toEqual([0]);
  });

  it("컨테이너의 data-map-state가 loading에서 ready로 바뀐다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    expect(mapState()).toBe("loading");
    const map = await waitForMap();
    expect(mapState()).toBe("loading");

    settle(map);

    await waitFor(() => expect(mapState()).toBe("ready"));
    expect(screen.queryByText(messages.basemapNotice.text)).not.toBeInTheDocument();
  });

  it("불러오는 동안에만 불러오는 중 표시를 보인다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    expect(screen.getByText(messages.map.loading)).toBeInTheDocument();
    const map = await waitForMap();

    settle(map);

    await waitFor(() => expect(screen.queryByText(messages.map.loading)).not.toBeInTheDocument());
  });

  it("지도 캔버스를 설명 문구와 연결한다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    const map = await waitForMap();

    const description = screen.getByText(messages.map.description);
    expect(description.id).not.toBe("");
    expect(map.canvas.getAttribute("aria-describedby")).toBe(description.id);
  });

  it("지도가 만들어지면 중심과 줌을, 마우스를 움직이면 좌표를 저장소에 알린다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    const map = await waitForMap();
    expect(useMapStore.getState().viewport).toEqual({ lng: 129.2247, lat: 35.8562, zoom: 10.4 });

    act(() => map.emit("mousemove", { point: { x: 10, y: 10 }, lngLat: { lng: 129.1, lat: 35.9 } }));
    expect(useMapStore.getState().pointer).toEqual({ lng: 129.1, lat: 35.9 });

    act(() => map.emit("mouseout"));
    expect(useMapStore.getState().pointer).toBeNull();

    map.center = { lng: 129.3, lat: 35.7 };
    map.zoom = 12;
    act(() => map.emit("move"));
    expect(useMapStore.getState().viewport).toEqual({ lng: 129.3, lat: 35.7, zoom: 12 });
  });
});

describe("배경지도 안내와 복구", () => {
  it("배경지도를 받지 못하면 fallback이 되고 안내가 보인다", async () => {
    stubFetch({});
    render(<MapView />);

    await waitFor(() => expect(mapState()).toBe("fallback"));

    expect(screen.getByText(messages.basemapNotice.text)).toBeVisible();
    expect(screen.getByRole("button", { name: "다시 시도" })).toBeEnabled();
    expect(FakeMap.last.options["style"]).toEqual(createBlankStyle());
  });

  it("다시 시도하면 일반 지도로 돌아오고 안내가 사라진다", async () => {
    const user = userEvent.setup();
    const fetchMock = stubFetch({});
    render(<MapView />);
    await waitFor(() => expect(mapState()).toBe("fallback"));
    const map = FakeMap.last;
    map.styleCalls.length = 0;

    fetchMock.mockImplementation(async () => jsonResponse(STYLE));
    await user.click(screen.getByRole("button", { name: "다시 시도" }));

    await waitFor(() => expect(mapState()).toBe("loading"));
    expect(screen.queryByText(messages.basemapNotice.text)).not.toBeInTheDocument();
    expect(map.styleCalls).toHaveLength(1);
    settle(map);
    await waitFor(() => expect(mapState()).toBe("ready"));
    expect(FakeMap.instances).toHaveLength(1);
  });

  it("다시 시도했는데도 연결되지 않으면 그렇다고 알리고 안내를 유지한다", async () => {
    const user = userEvent.setup();
    stubFetch({});
    render(<MapView />);
    await waitFor(() => expect(mapState()).toBe("fallback"));

    await user.click(screen.getByRole("button", { name: "다시 시도" }));

    expect(await screen.findByText(messages.basemapNotice.retryFailed)).toBeInTheDocument();
    expect(mapState()).toBe("fallback");
    expect(screen.getByRole("button", { name: "다시 시도" })).toBeEnabled();
  });

  it("타일 요청이 계속 실패하면 같은 안내를 보인다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    const map = await waitForMap();
    settle(map);
    await waitFor(() => expect(mapState()).toBe("ready"));

    act(() => {
      for (let i = 0; i < 4; i += 1) {
        map.emit("error", { error: new Error("tile"), sourceId: "openmaptiles", tile: {} });
      }
    });

    await waitFor(() => expect(mapState()).toBe("fallback"));
    expect(screen.getByText(messages.basemapNotice.text)).toBeVisible();
  });
});

describe("조작", () => {
  it("전체 보기 요청이 오면 경주시 범위로 이동한다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    const map = await waitForMap();
    expect(map.fitBounds).not.toHaveBeenCalled();

    act(() => useMapStore.getState().requestFit());

    expect(map.fitBounds).toHaveBeenCalledTimes(1);
    expect(map.fitBounds.mock.calls[0]?.[0]).toEqual(STUDY_AREA_BOUNDS);
  });

  it("배경 없음을 고르면 단색 배경으로 바꾼다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    const map = await waitForMap();
    settle(map);
    await waitFor(() => expect(mapState()).toBe("ready"));
    map.styleCalls.length = 0;

    act(() => useMapStore.getState().setBasemap("none"));

    expect(map.styleCalls).toHaveLength(1);
    expect(map.styleCalls[0]?.style).toEqual(createBlankStyle());
    settle(map);
    await waitFor(() => expect(mapState()).toBe("ready"));
    expect(screen.queryByText(messages.basemapNotice.text)).not.toBeInTheDocument();
  });

  it("지도 칸의 크기가 바뀌면 지도를 다시 맞춘다", async () => {
    let notify: ResizeObserverCallback = () => undefined;
    class FakeResizeObserver {
      constructor(callback: ResizeObserverCallback) {
        notify = callback;
      }
      observe(): void {}
      unobserve(): void {}
      disconnect(): void {}
    }
    vi.stubGlobal("ResizeObserver", FakeResizeObserver);
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      callback(0);
      return 1;
    });
    vi.stubGlobal("cancelAnimationFrame", () => undefined);
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    const map = await waitForMap();

    act(() => notify([], {} as ResizeObserver));

    expect(map.resize).toHaveBeenCalledTimes(1);
  });
});

describe("주소로 찾기", () => {
  beforeEach(() => useAddressStore.setState({ choice: null }));

  const marks = (map: FakeMap) => (map.getSource(MARK_SOURCE_ID)?.data as { features: unknown[] } | undefined)?.features;

  async function ready(): Promise<FakeMap> {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    render(<MapView />);
    const map = await waitForMap();
    settle(map);
    await waitFor(() => expect(mapState()).toBe("ready"));
    return map;
  }

  it("찾는 칸은 지도 캔버스 뒤, 왼쪽 위 알림 묶음의 맨 앞에 둔다", async () => {
    const map = await ready();

    const search = screen.getByRole("search", { name: "주소로 찾기" });
    expect(map.canvas.compareDocumentPosition(search) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const box = screen.getByTestId("map-address-search");
    expect(box.parentElement?.firstElementChild).toBe(box);
    expect(box.parentElement).toHaveClass("top-3", "right-14", "pointer-events-none");
    expect(box).toHaveClass("pointer-events-auto", "max-w-[320px]");
  });

  it("고른 주소를 지도에 표시하고 범위로 옮기며, 배경을 바꿔도 남고, 지우면 비운다", async () => {
    const map = await ready();
    const match = makeMatch("shops");

    act(() => useAddressStore.getState().choose(match, "map"));

    expect(marks(map)).toHaveLength(2);
    const [west, south, east, north] = match.place.bounds;
    expect(map.fitBounds.mock.calls.at(-1)?.[0]).toEqual([
      [west, south],
      [east, north],
    ]);

    act(() => useMapStore.getState().setBasemap("none"));
    settle(map);
    await waitFor(() => expect(mapState()).toBe("ready"));

    expect(marks(map)).toHaveLength(2);
    expect(MARK_LAYER_IDS.every((id) => map.getLayer(id))).toBe(true);

    act(() => useAddressStore.getState().clear());

    expect(marks(map)).toHaveLength(0);
  });
});

describe("정리", () => {
  it("StrictMode에서 지도는 하나만 만들어지고, 화면을 떠나면 한 번 정리된다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });

    const { unmount } = render(
      <StrictMode>
        <MapView />
      </StrictMode>,
    );
    const map = await waitForMap();
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(FakeMap.instances).toHaveLength(1);
    expect(setWorkerUrl).toHaveBeenCalledTimes(1);
    expect(map.removeCount).toBe(0);

    unmount();

    expect(map.removeCount).toBe(1);
    map.emit("mousemove", { point: { x: 10, y: 10 }, lngLat: { lng: 1, lat: 2 } });
    expect(useMapStore.getState().pointer).toBeNull();
  });

  it("다녀오면 보던 자리에서 열고, 앞의 지도가 따른 범위 부탁을 다시 따르지 않는다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    const first = render(<MapView />);
    const before = await waitForMap();
    settle(before);
    act(() => useMapStore.getState().requestBounds([129.1, 35.8, 129.2, 35.9]));
    expect(before.fitBounds).toHaveBeenCalledTimes(1);
    act(() => {
      useMapStore.getState().setViewport({ lng: 129.25, lat: 35.85, zoom: 13 });
      useMapStore.getState().setRetrying(true);
    });

    first.unmount();

    // 지도와 함께 사라진 상태는 처음으로, 보던 자리는 그대로
    expect(useMapStore.getState()).toMatchObject({ phase: "loading", retrying: false, pointer: null });
    expect(useMapStore.getState().viewport).toEqual({ lng: 129.25, lat: 35.85, zoom: 13 });

    FakeMap.reset();
    render(<MapView />);
    const after = await waitForMap();

    expect(after.options).toMatchObject({ center: [129.25, 35.85], zoom: 13 });
    expect(after.fitBounds).not.toHaveBeenCalled();
  });

  it("다녀와서 지도를 만드는 사이에 온 범위 부탁은 따른다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    useMapStore.getState().setViewport({ lng: 129.25, lat: 35.85, zoom: 13 });

    render(<MapView />);
    act(() => useMapStore.getState().requestBounds([129.1, 35.8, 129.2, 35.9]));
    const map = await waitForMap();

    expect(map.fitBounds).toHaveBeenCalledTimes(1);
  });

  it("지도가 만들어지기 전에 떠나면 지도를 만들지 않는다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });
    const { unmount } = render(<MapView />);

    unmount();
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(FakeMap.instances).toHaveLength(0);
  });

  it("스타일을 받는 도중에 떠나도 지도를 만들지 않는다", async () => {
    stubFetch({ [STYLE_ROUTE]: () => new Promise<Response>(() => undefined) });
    const { unmount } = render(<MapView />);
    await new Promise((resolve) => setTimeout(resolve, 20));

    unmount();
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(FakeMap.instances).toHaveLength(0);
  });
});

describe("지도를 만들 수 없을 때", () => {
  it("지도 구성요소를 불러오지 못하면 원인을 알리고 불러오는 중 표시를 거둔다", async () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });

    render(<MapView loadMaplibre={() => Promise.reject(new Error("chunk"))} />);

    expect(await screen.findByRole("alert")).toHaveTextContent(messages.map.loadFailed);
    expect(screen.queryByText(messages.map.loading)).not.toBeInTheDocument();
    expect(FakeMap.instances).toHaveLength(0);
    expect(consoleError).toHaveBeenCalled();
  });

  it("불러오기에 실패하기 전에 화면을 떠나면 오류를 띄우지 않는다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    let fail: (error: Error) => void = () => undefined;
    const { unmount } = render(
      <MapView
        loadMaplibre={() =>
          new Promise((_resolve, reject) => {
            fail = reject;
          })
        }
      />,
    );

    unmount();
    fail(new Error("chunk"));
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(useMapStore.getState().fatalError).toBeNull();
  });

  it("원인과 할 일을 한국어로 알린다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    FakeMap.failOnConstruct = new Error("WebGL을 쓸 수 없다");
    stubFetch({ [STYLE_ROUTE]: () => jsonResponse(STYLE) });

    render(<MapView />);

    expect(await screen.findByRole("alert")).toHaveTextContent(messages.map.fatal);
    expect(screen.queryByText(messages.map.loading)).not.toBeInTheDocument();
  });
});

describe("격자 고르기", () => {
  const selection = () => useMapStore.getState().selection;

  async function ready(): Promise<{ map: FakeMap; fetchMock: ReturnType<typeof stubFetch> }> {
    const fetchMock = stubFetch({
      [STYLE_ROUTE]: () => jsonResponse(STYLE),
      "/api/v1/cells/at": () => jsonResponse(makeCell()),
    });
    render(<MapView />);
    const map = await waitForMap();
    settle(map);
    return { map, fetchMock };
  }

  const cellRequests = (fetchMock: ReturnType<typeof stubFetch>) =>
    fetchMock.mock.calls.map(([input]) => String(input)).filter((url) => url.includes("/cells/"));

  const crosshair = () => document.querySelector("[data-crosshair]");

  beforeEach(() => {
    clearSelection();
    useMapStore.setState(initialMapState);
  });

  it("지도를 누르면 그 위치의 격자를 고른다", async () => {
    const { map, fetchMock } = await ready();

    act(() => map.emit("click", { lngLat: { lng: 129.21, lat: 35.84 } }));

    await waitFor(() => expect(selection().status).toBe("ready"));
    expect(cellRequests(fetchMock)).toEqual(["/api/v1/cells/at?lon=129.21&lat=35.84"]);
  });

  it("키보드로 초점을 주면 십자를 보이고, Enter로 화면 가운데를 고르고 Esc로 푼다", async () => {
    const user = userEvent.setup();
    const { map, fetchMock } = await ready();
    map.center = { lng: 129.25, lat: 35.85 };
    expect(crosshair()).toBeNull();

    await user.tab();
    expect(map.canvas).toHaveFocus();
    expect(crosshair()).not.toBeNull();

    await user.keyboard("{Enter}");
    await waitFor(() => expect(selection().status).toBe("ready"));
    expect(cellRequests(fetchMock)).toEqual(["/api/v1/cells/at?lon=129.25&lat=35.85"]);

    await user.keyboard("{Escape}");
    expect(selection()).toEqual({ status: "none" });
  });

  it("마우스로 눌러 온 초점에는 십자를 보이지 않고, 키를 누르면 보인다", async () => {
    const user = userEvent.setup();
    const { map } = await ready();

    await user.click(map.canvas);
    expect(map.canvas).toHaveFocus();
    expect(crosshair()).toBeNull();

    await user.keyboard("{ArrowLeft}");
    expect(crosshair()).not.toBeNull();

    await user.tab({ shift: true });
    expect(crosshair()).toBeNull();
  });

  it("고르기를 꺼 두면 누르거나 Enter를 눌러도 고르지 않고 십자도 없다", async () => {
    const user = userEvent.setup();
    const { map, fetchMock } = await ready();
    act(() => useMapStore.getState().setCellSelectionEnabled(false));

    act(() => map.emit("click", { lngLat: { lng: 129.21, lat: 35.84 } }));
    await user.tab();
    await user.keyboard("{Enter}");

    expect(crosshair()).toBeNull();
    expect(cellRequests(fetchMock)).toEqual([]);
    expect(selection()).toEqual({ status: "none" });
  });

  it("범위를 부탁하면 그곳으로 옮긴다(줌 16까지)", async () => {
    const { map } = await ready();

    act(() => useMapStore.getState().requestBounds([129.2, 35.8, 129.3, 35.9]));

    expect(map.fitBounds).toHaveBeenLastCalledWith(
      [
        [129.2, 35.8],
        [129.3, 35.9],
      ],
      expect.objectContaining({ maxZoom: 16 }),
    );
  });
});
