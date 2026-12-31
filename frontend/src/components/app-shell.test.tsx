import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/components/app-shell";
import type * as LayersPanelModule from "@/components/layers-panel";
import { initialHistoryState, useHistoryStore } from "@/lib/histmap/store";
import { initialInfoState, useInfoStore } from "@/lib/info/store";
import { STUDY_AREA_BOUNDS } from "@/lib/map/config";
import { createBlankStyle } from "@/lib/map/basemap-style";
import { clearSelection, selectCell } from "@/lib/selection";
import type { PolygonGeometry } from "@/lib/api";
import { initialMapState, useMapStore } from "@/lib/store";
import type { DrawEngineEvents } from "@/lib/zone/draw-engine";
import { initialDrawState, useDrawStore } from "@/lib/zone/draw-store";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE } from "@/lib/zone/testing";
import { makeCell, makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { FakeMap } from "@/test-utils/fake-maplibre";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { installMatchMedia, type MatchMediaController } from "@/test-utils/match-media";

vi.mock("maplibre-gl", async () => {
  const fake = await import("@/test-utils/fake-maplibre");
  /** 그리기가 건드리는 부분을 더한 가짜 지도 */
  class Map extends fake.FakeMap {
    readonly dragPan = { enable: () => undefined };
    readonly doubleClickZoom = { enable: () => undefined, disable: () => undefined };
    getBounds() {
      return { contains: () => true };
    }
    project([lng, lat]: [number, number]) {
      return { x: lng * 100_000, y: lat * 100_000 };
    }
  }
  return {
    Map,
    NavigationControl: fake.FakeNavigationControl,
    ScaleControl: fake.FakeScaleControl,
    setWorkerUrl: fake.setWorkerUrl,
    addProtocol: fake.addProtocol,
  };
});

// 화면 뼈대(AppShell)가 다시 그려지면 레이어 패널도 다시 그려진다. 그 횟수를 센다.
const renders = vi.hoisted(() => ({ layersPanel: 0 }));
vi.mock("@/components/layers-panel", async (importOriginal) => {
  const actual = await importOriginal<typeof LayersPanelModule>();
  return {
    ...actual,
    LayersPanel: (props: Parameters<typeof actual.LayersPanel>[0]) => {
      renders.layersPanel += 1;
      return <actual.LayersPanel {...props} />;
    },
  };
});

// 그리기 도구(Terra Draw)는 가짜로 바꾼다. 화면이 도구를 부르는 것과 도구가 알려 오는 것만 본다.
const engines = vi.hoisted(
  () =>
    [] as {
      events: DrawEngineEvents;
      shape: PolygonGeometry | null;
      destroyed: boolean;
    }[],
);
vi.mock("@/lib/zone/draw-engine", () => ({
  loadTerraDrawEngine: async () => (_map: unknown, events: DrawEngineEvents) => {
    const engine = { events, shape: null as PolygonGeometry | null, destroyed: false };
    engines.push(engine);
    return {
      draw: () => undefined,
      edit: (geometry: PolygonGeometry) => void (engine.shape = geometry),
      current: () => engine.shape,
      hasDraft: () => false,
      reset: () => undefined,
      setDeleting: () => undefined,
      destroy: () => void (engine.destroyed = true),
    };
  },
}));

const STYLE = { version: 8, sources: {}, layers: [{ id: "bg", type: "background" }] };

function stubBackends(): void {
  stubFetch({
    "styles/positron": () => jsonResponse(STYLE),
    "/api/v1/health": () =>
      jsonResponse({ status: "ok", app: "chigis", version: "0.1.0", data_ready: false }),
  });
}

function toggle(name: string): HTMLElement {
  return screen.getByRole("button", { name });
}

function panel(id: "layers" | "info" | "zone"): HTMLElement {
  const element = document.getElementById(`panel-${id}`);
  if (!element) throw new Error(`패널이 없다: ${id}`);
  return element;
}

let media: MatchMediaController;

beforeEach(() => {
  FakeMap.reset();
  useMapStore.setState(initialMapState);
  useZoneStore.getState().reset();
  useDrawStore.setState(initialDrawState());
  useHistoryStore.setState(initialHistoryState);
  useInfoStore.setState(initialInfoState);
  engines.length = 0;
  window.localStorage.clear();
  stubBackends();
});

/** 앞서 저장해 둔 것처럼 브라우저에 구역을 남긴다. */
function saveZone(): string {
  useZoneStore.getState().load(window.localStorage);
  const id = useZoneStore.getState().addZone(SQUARE)!;
  useZoneStore.getState().reset();
  return id;
}

/** 지도가 만들어지고 스타일이 준비될 때까지 */
async function readyMap(): Promise<FakeMap> {
  await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
  const map = FakeMap.last;
  act(() => {
    map.emit("style.load");
    map.emit("idle");
  });
  return map;
}

const zoneFeatures = (map: FakeMap): unknown[] =>
  (map.getSource("chigis-zones")?.data as { features: unknown[] } | undefined)?.features ?? [];

describe("화면 구성", () => {
  beforeEach(() => {
    media = installMatchMedia(1440);
  });

  it("도구 막대, 지도, 상태 표시줄이 있고 제품 이름이 제목이다", () => {
    render(<AppShell />);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("CHIGIS");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("경주시 문화유산 사전 검토");
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo", { name: "상태 표시줄" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "도구 막대" })).toBeInTheDocument();
  });

  it("넓은 화면에서는 레이어 패널만 열려 있다", () => {
    render(<AppShell />);

    expect(toggle("레이어")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("레이어")).toHaveAttribute("aria-controls", "panel-layers");
    expect(toggle("정보")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("정보")).toHaveAttribute("aria-controls", "panel-info");
    expect(panel("layers")).toBeVisible();
    expect(panel("info")).not.toBeVisible();
    expect(panel("layers")).toHaveAttribute("data-explicit", "false");
  });

  it("aria-controls가 가리키는 요소가 실제로 있다", () => {
    render(<AppShell />);

    for (const name of ["레이어", "정보"]) {
      const id = toggle(name).getAttribute("aria-controls");
      expect(id).not.toBeNull();
      expect(document.getElementById(id ?? "")).toBeInTheDocument();
    }
  });

  it("정보 버튼을 누르면 정보 패널이 열리고 초점이 패널 제목으로 간다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);

    await user.click(toggle("정보"));

    expect(toggle("정보")).toHaveAttribute("aria-expanded", "true");
    expect(panel("info")).toBeVisible();
    expect(panel("info")).toHaveAttribute("data-explicit", "true");
    expect(panel("layers")).toBeVisible();
    expect(within(panel("info")).getByRole("heading", { level: 2, name: "정보" })).toHaveFocus();
  });

  it("키보드(Enter)로 정보를 열고 Esc로 닫으면 초점이 정보 버튼으로 돌아온다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    toggle("정보").focus();

    await user.keyboard("{Enter}");
    expect(panel("info")).toBeVisible();
    expect(within(panel("info")).getByRole("heading", { level: 2, name: "정보" })).toHaveFocus();

    await user.keyboard("{Escape}");

    expect(panel("info")).not.toBeVisible();
    expect(toggle("정보")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("정보")).toHaveFocus();
  });

  it("스페이스 키로도 열린다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    toggle("정보").focus();

    await user.keyboard(" ");

    expect(panel("info")).toBeVisible();
  });

  it("패널 안의 닫기 버튼으로 닫으면 초점이 해당 버튼으로 돌아온다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await user.click(toggle("정보"));

    await user.click(within(panel("info")).getByRole("button", { name: "닫기" }));

    expect(panel("info")).not.toBeVisible();
    expect(toggle("정보")).toHaveFocus();
  });

  it("레이어 패널 안에서 누른 Esc는 레이어 패널을 닫는다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    within(panel("layers")).getByRole("radio", { name: /일반 지도/ }).focus();

    await user.keyboard("{Escape}");

    expect(panel("layers")).not.toBeVisible();
    expect(toggle("레이어")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("레이어")).toHaveFocus();
  });

  it("도킹 패널이 열려 있어도 패널 밖에서 누른 Esc는 아무것도 하지 않는다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await user.click(toggle("정보"));
    toggle("전체 보기").focus();

    await user.keyboard("{Escape}");

    expect(panel("info")).toBeVisible();
    expect(panel("layers")).toBeVisible();
    expect(toggle("전체 보기")).toHaveFocus();
  });

  it("레이어 버튼을 눌러 레이어 패널을 닫고 다시 열 수 있다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);

    await user.click(toggle("레이어"));
    expect(panel("layers")).not.toBeVisible();
    expect(toggle("레이어")).toHaveAttribute("aria-expanded", "false");

    await user.click(toggle("레이어"));
    expect(panel("layers")).toBeVisible();
    expect(within(panel("layers")).getByRole("heading", { level: 2 })).toHaveFocus();
  });

  it("배경지도 선택이 지도에 반영된다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
    const map = FakeMap.last;
    act(() => {
      map.emit("style.load");
      map.emit("idle");
    });

    await user.click(screen.getByRole("radio", { name: /배경 없음/ }));

    expect(map.styleCalls.at(-1)?.style).toEqual(createBlankStyle());
  });

  it("전체 보기 버튼이 지도를 경주시 범위로 이동한다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));

    await user.click(toggle("전체 보기"));

    expect(FakeMap.last.fitBounds).toHaveBeenCalledTimes(1);
    expect(FakeMap.last.fitBounds.mock.calls[0]?.[0]).toEqual(STUDY_AREA_BOUNDS);
  });

  it("상태 표시줄이 지도 중심과 서버 상태를 보여 준다", async () => {
    render(<AppShell />);

    expect(await screen.findByText("분석 데이터 없음")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("경도 129.22470")).toBeInTheDocument());
    expect(screen.getByText("위도 35.85620")).toBeInTheDocument();
    // 가짜 지도의 줌 10.4, 위도 35.8562: 픽셀당 46.95m ÷ 0.00028 = 167,680 → 유효숫자 3자리 168,000
    expect(screen.getByText("1:168,000")).toBeInTheDocument();
    expect(screen.getByText("표시 EPSG:3857 · 분석 EPSG:5179")).toBeInTheDocument();
  });

  it("아직 없는 기능의 버튼이나 자리 표시를 두지 않는다", () => {
    render(<AppShell />);

    expect(screen.queryByText(/준비 중/)).not.toBeInTheDocument();
    const names = screen.getAllByRole("button").map((button) => button.textContent);
    expect(names).toEqual(expect.not.arrayContaining(["구역 그리기", "범례", "보고서"]));
  });
});

describe("좁은 화면(1024px 미만)", () => {
  beforeEach(() => {
    media = installMatchMedia(390);
  });

  it("패널이 모두 닫혀 있다", () => {
    render(<AppShell />);

    expect(toggle("레이어")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("정보")).toHaveAttribute("aria-expanded", "false");
    expect(panel("layers")).not.toBeVisible();
    expect(panel("info")).not.toBeVisible();
  });

  it("한 패널을 열면 다른 패널은 닫힌다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);

    await user.click(toggle("레이어"));
    expect(panel("layers")).toBeVisible();

    await user.click(toggle("정보"));

    expect(panel("info")).toBeVisible();
    expect(panel("layers")).not.toBeVisible();
    expect(toggle("레이어")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("정보")).toHaveAttribute("aria-expanded", "true");
  });

  it("겹쳐 열린 패널은 초점이 어디 있든 Esc로 닫히고 초점이 버튼으로 돌아간다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await user.click(toggle("정보"));
    toggle("전체 보기").focus();

    await user.keyboard("{Escape}");

    expect(panel("info")).not.toBeVisible();
    expect(toggle("정보")).toHaveFocus();
  });

  it("다른 화면 메뉴가 열려 있으면 Esc는 메뉴만 닫고, 다음 Esc가 뒤의 패널을 닫는다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await user.click(toggle("정보"));
    await user.click(toggle("다른 화면"));
    expect(screen.getByRole("navigation", { name: "다른 화면" })).toBeVisible();

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("navigation", { name: "다른 화면" })).not.toBeInTheDocument();
    expect(toggle("다른 화면")).toHaveFocus();
    expect(panel("info")).toBeVisible();

    await user.keyboard("{Escape}");

    expect(panel("info")).not.toBeVisible();
  });

  it("열린 패널이 없을 때 누른 Esc는 초점을 옮기지 않는다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    toggle("전체 보기").focus();

    await user.keyboard("{Escape}");

    expect(toggle("전체 보기")).toHaveFocus();
  });

  it("넓은 화면으로 바뀌면 사용자가 정한 상태를 유지한 채 도킹된다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await user.click(toggle("정보"));

    act(() => media.setWidth(1440));

    expect(panel("info")).toBeVisible();
    expect(toggle("정보")).toHaveAttribute("aria-expanded", "true");
  });
});

describe("선택한 격자 패널", () => {
  const cellPanel = () => document.getElementById("panel-cell")!;

  function stubWithAnalysis(): void {
    stubFetch({
      "styles/positron": () => jsonResponse(STYLE),
      "/api/v1/health": () => jsonResponse({ status: "ok", app: "chigis", version: "0.1.0", data_ready: true }),
      "/api/v1/meta": () => jsonResponse(makeMeta()),
      "/api/v1/cells/at": () => jsonResponse(makeCell()),
    });
  }

  beforeEach(() => {
    media = installMatchMedia(1440);
    clearSelection();
    useMapStore.setState(initialMapState);
    stubWithAnalysis();
  });

  it("분석 정보를 받아 자료 상태를 지도 위에 적는다. 시뮬레이션 자료는 넓은 화면에서도 둔다", async () => {
    render(<AppShell />);
    const badge = await screen.findByTestId("data-status");
    expect(badge).toHaveTextContent("시뮬레이션 데이터");
    expect(badge).not.toHaveClass("lg:hidden");
  });

  it("실험적 산출은 상태 표시줄이 좁아지는 화면에서만 지도 위에 둔다", async () => {
    const meta = makeMeta();
    const experimental = { ...meta, analysis: { ...meta.analysis, data_status: "experimental" } };
    stubFetch({ "styles/positron": () => jsonResponse(STYLE), "/api/v1/meta": () => jsonResponse(experimental) });
    render(<AppShell />);
    const badge = await screen.findByTestId("data-status");
    expect(badge).toHaveTextContent("실험적 산출");
    expect(badge).toHaveClass("lg:hidden");
  });

  it("지도를 움직이거나 값을 가리켜도 상태 표시줄만 바뀌고 화면 전체를 다시 그리지 않는다", async () => {
    stubFetch({ "styles/positron": () => jsonResponse(STYLE), "/api/v1/meta": () => jsonResponse(makeMeta()) });
    render(<AppShell />);
    await screen.findByRole("list", { name: "종합 위험도 범례" });
    const before = renders.layersPanel;

    act(() => {
      useMapStore.setState({ viewport: { lng: 129.3, lat: 35.9, zoom: 12.4 } });
      useMapStore.setState({ pointer: { lng: 129.31, lat: 35.91 }, hover: { cellId: "100m_E1155200_N1761100", value: 87 } });
    });

    expect(screen.getByRole("contentinfo")).toHaveTextContent("129.31000");
    expect(screen.getByRole("contentinfo")).toHaveTextContent("종합 위험도 87 높음");
    expect(renders.layersPanel).toBe(before);
  });

  it("어디서든 격자를 고르면 열리고, 정보 패널은 닫히며, 결과를 읽어 준다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await user.click(toggle("정보"));

    await act(() => selectCell({ lon: 129.3, lat: 35.9 }));

    expect(cellPanel()).toBeVisible();
    expect(panel("info")).not.toBeVisible();
    // 겹치는 구역이 있으면 점수보다 먼저 읽는다. 세 지표는 따로 읽는다.
    expect(
      screen.getByText(
        "선택한 격자: 지정·보호구역과 겹칩니다, 종합 위험도 87.2 높음, 데이터 신뢰도 66.4 높음, 예측 불확실성 12.3 보통",
      ),
    ).toBeInTheDocument();
  });

  it("키보드로 닫으면 지도에 초점을 주고, 선택은 남는다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
    await act(() => selectCell({ lon: 129.3, lat: 35.9 }));
    const focus = vi.spyOn(FakeMap.last.canvas, "focus");

    within(cellPanel()).getByRole("button", { name: "닫기" }).focus();
    await user.keyboard("{Enter}");

    expect(cellPanel()).not.toBeVisible();
    expect(focus).toHaveBeenCalled();
    expect(useMapStore.getState().selection.status).toBe("ready");
  });

  it("선택 해제를 누르면 선택을 풀고 패널을 닫는다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);
    await act(() => selectCell({ lon: 129.3, lat: 35.9 }));

    await user.click(within(cellPanel()).getByRole("button", { name: "선택 해제" }));

    expect(cellPanel()).not.toBeVisible();
    expect(useMapStore.getState().selection).toEqual({ status: "none" });
  });

  it("좁은 화면에서는 패널 제목으로 초점을 옮긴다", async () => {
    media.setWidth(390);
    render(<AppShell />);

    await act(() => selectCell({ lon: 129.3, lat: 35.9 }));

    expect(within(cellPanel()).getByRole("heading", { level: 2 })).toHaveFocus();
  });
});

describe("개발 구역", () => {
  beforeEach(() => {
    media = installMatchMedia(1440);
  });

  it("도구 막대의 레이어 다음에 개발 구역 버튼을 둔다", () => {
    render(<AppShell />);

    const toolbar = screen.getByRole("group", { name: "도구 막대" });
    expect(within(toolbar).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "다른 화면",
      "레이어",
      "개발 구역",
      "전체 보기",
      "정보",
    ]);
    expect(toggle("개발 구역")).toHaveAttribute("aria-controls", "panel-zone");
    expect(toggle("개발 구역")).toHaveAttribute("aria-expanded", "false");
  });

  it("열면 제목에 초점을 주고, 정보와 같은 자리를 써서 하나만 열린다. Esc로 닫으면 버튼으로 돌아온다", async () => {
    const user = userEvent.setup();
    render(<AppShell />);

    await user.click(toggle("개발 구역"));
    expect(panel("zone")).toBeVisible();
    expect(within(panel("zone")).getByRole("heading", { level: 2, name: "개발 구역" })).toHaveFocus();

    await user.click(toggle("정보"));
    expect(panel("zone")).not.toBeVisible();

    await user.click(toggle("개발 구역"));
    expect(panel("info")).not.toBeVisible();
    await user.keyboard("{Escape}");
    expect(panel("zone")).not.toBeVisible();
    expect(toggle("개발 구역")).toHaveFocus();
  });

  it("저장한 구역은 패널을 열지 않아도 지도에 보이고, 배경지도를 바꿔도 남는다", async () => {
    saveZone();
    const user = userEvent.setup();
    render(<AppShell />);
    const map = await readyMap();

    expect(zoneFeatures(map)).toHaveLength(1);
    expect(panel("zone")).not.toBeVisible();

    await user.click(screen.getByRole("radio", { name: /배경 없음/ }));
    act(() => map.emit("style.load"));

    expect(zoneFeatures(map)).toHaveLength(1);
  });

  it("패널에서 지운 구역은 지도에서도 사라진다", async () => {
    saveZone();
    const user = userEvent.setup();
    render(<AppShell />);
    const map = await readyMap();
    await user.click(toggle("개발 구역"));

    await user.click(within(panel("zone")).getByRole("button", { name: "삭제" }));
    await user.click(within(panel("zone")).getByRole("button", { name: "삭제하기" }));

    expect(zoneFeatures(map)).toHaveLength(0);
  });

  it("좁은 화면에서 지도에서 보기를 누르면 패널을 닫고 지도를 옮긴 뒤 초점을 지도에 둔다", async () => {
    media.setWidth(390);
    saveZone();
    const user = userEvent.setup();
    render(<AppShell />);
    const map = await readyMap();
    const focus = vi.spyOn(map.canvas, "focus");
    await user.click(toggle("개발 구역"));

    await user.click(within(panel("zone")).getByRole("button", { name: "지도에서 보기" }));

    expect(panel("zone")).not.toBeVisible();
    expect(map.fitBounds).toHaveBeenCalledTimes(1);
    expect(focus).toHaveBeenCalled();
  });

  it("넓은 화면에서는 지도에서 보기를 눌러도 패널이 그대로다", async () => {
    saveZone();
    const user = userEvent.setup();
    render(<AppShell />);
    await readyMap();
    await user.click(toggle("개발 구역"));

    await user.click(within(panel("zone")).getByRole("button", { name: "지도에서 보기" }));

    expect(panel("zone")).toBeVisible();
  });

  it("결과에서 격자를 열면 선택한 격자 패널로 바뀌고 초점이 그 제목으로 간다", async () => {
    stubFetch({
      "styles/positron": () => jsonResponse(STYLE),
      "/api/v1/meta": () => jsonResponse(makeMeta()),
      "/api/v1/zones/analyze": () => jsonResponse(makeZoneAnalysis()),
      "/api/v1/cells/": () => jsonResponse(makeCell()),
    });
    saveZone();
    const user = userEvent.setup();
    render(<AppShell />);
    await user.click(toggle("개발 구역"));
    await user.selectOptions(within(panel("zone")).getByLabelText("개발 유형"), "housing");
    await user.click(within(panel("zone")).getByRole("button", { name: /^분석/ }));

    await user.click(await within(panel("zone")).findByRole("button", { name: "최고 점수 격자 보기" }));

    expect(panel("zone")).not.toBeVisible();
    const cell = document.getElementById("panel-cell")!;
    expect(cell).toBeVisible();
    expect(within(cell).getByRole("heading", { level: 2 })).toHaveFocus();
  });
});

describe("개발 구역 그리기와 편집", () => {
  beforeEach(() => {
    media = installMatchMedia(1440);
  });

  const bar = () => screen.queryByRole("region", { name: "그리기 안내" });
  const zonePanel = () => within(panel("zone"));
  const engineReady = (count = 1) => waitFor(() => expect(engines).toHaveLength(count));
  const names = () => useZoneStore.getState().zones.map((zone) => zone.name);

  async function openZonePanel(user: ReturnType<typeof userEvent.setup>) {
    render(<AppShell />);
    const map = await readyMap();
    await user.click(toggle("개발 구역"));
    return map;
  }

  it("그리는 동안 안내 띠를 두고 패널은 잠그며, 취소하면 원래대로 돌린다", async () => {
    const user = userEvent.setup();
    await openZonePanel(user);
    expect(bar()).not.toBeInTheDocument();

    await user.click(zonePanel().getByRole("button", { name: "다각형 그리기" }));

    expect(bar()).toHaveTextContent("지도를 눌러 꼭짓점을 찍으세요");
    expect(within(bar()!).getByRole("button", { name: "그리기 완료" })).toBeVisible();
    expect(panel("zone")).toBeVisible();
    expect(zonePanel().getByText(/지도에서 그리거나 고치는 중입니다/)).toBeVisible();
    expect(zonePanel().getByRole("button", { name: "원형 그리기" }).closest("[inert]")).not.toBeNull();
    // 안의 조작이 모두 잠기므로 내용 영역이 초점을 받아야 키보드로 스크롤할 수 있다.
    expect(zonePanel().getByRole("group", { name: "개발 구역" })).toHaveAttribute("tabindex", "0");
    expect(useMapStore.getState().cellSelectionEnabled).toBe(false);
    await engineReady();

    await user.click(within(bar()!).getByRole("button", { name: "취소" }));

    expect(bar()).not.toBeInTheDocument();
    expect(engines[0]?.destroyed).toBe(true);
    expect(zonePanel().getByRole("button", { name: "원형 그리기" }).closest("[inert]")).toBeNull();
    expect(zonePanel().queryByRole("group", { name: "개발 구역" })).not.toBeInTheDocument();
    expect(screen.getByText("그리기를 취소했습니다.")).toBeInTheDocument();
    expect(zonePanel().getByRole("heading", { level: 2 })).toHaveFocus();
    await waitFor(() => expect(useMapStore.getState().cellSelectionEnabled).toBe(true));
  });

  it("좁은 화면에서는 그리는 동안 패널을 닫고, 끝나면 다시 열어 새 구역을 보인다", async () => {
    media.setWidth(390);
    const user = userEvent.setup();
    const map = await openZonePanel(user);

    await user.click(zonePanel().getByRole("button", { name: "원형 그리기" }));

    expect(panel("zone")).not.toBeVisible();
    expect(bar()).toHaveTextContent("원의 가운데에서 바깥쪽으로 끌어 그리세요");
    expect(within(bar()!).queryByRole("button", { name: "그리기 완료" })).not.toBeInTheDocument();
    await engineReady();

    act(() => engines[0]!.events.onFinish(SQUARE));

    expect(bar()).not.toBeInTheDocument();
    expect(panel("zone")).toBeVisible();
    expect(zonePanel().getByRole("heading", { level: 2 })).toHaveFocus();
    expect(zonePanel().getByRole("button", { name: "구역 1" })).toHaveAttribute("aria-pressed", "true");
    expect(zoneFeatures(map)).toHaveLength(1);
  });

  it("지도에서 누른 Enter는 그리기를 끝내고 Esc는 취소한다. 격자를 고르거나 패널을 닫지 않는다", async () => {
    const user = userEvent.setup();
    const map = await openZonePanel(user);
    await user.click(zonePanel().getByRole("button", { name: "다각형 그리기" }));
    await engineReady();
    engines[0]!.shape = SQUARE;

    act(() => map.canvas.focus());
    await user.keyboard("{Enter}");

    expect(names()).toEqual(["구역 1"]);
    expect(useMapStore.getState().selection).toEqual({ status: "none" });

    await user.click(zonePanel().getByRole("button", { name: "다각형 그리기" }));
    await engineReady(2);
    act(() => map.canvas.focus());
    await user.keyboard("{Escape}");

    expect(bar()).not.toBeInTheDocument();
    expect(names()).toEqual(["구역 1"]);
    expect(panel("zone")).toBeVisible();
  });

  it("패널 안에서 누른 Esc는 패널의 것이다. 그리기는 이어진다", async () => {
    const user = userEvent.setup();
    await openZonePanel(user);
    await user.click(zonePanel().getByRole("button", { name: "다각형 그리기" }));
    act(() => within(panel("layers")).getByRole("radio", { name: /일반 지도/ }).focus());

    await user.keyboard("{Escape}");

    expect(panel("layers")).not.toBeVisible();
    expect(bar()).toBeInTheDocument();
  });

  it("모양 고치기는 그 구역을 편집 도구에 맡기고, 꼭짓점 지우기를 켜고 끌 수 있다", async () => {
    saveZone();
    const user = userEvent.setup();
    const map = await openZonePanel(user);

    await user.click(zonePanel().getByRole("button", { name: "모양 고치기" }));
    await engineReady();

    expect(engines[0]!.shape).toEqual(SQUARE);
    expect(zoneFeatures(map)).toHaveLength(0);
    const remove = within(bar()!).getByRole("button", { name: "꼭짓점 지우기" });
    expect(remove).toHaveAttribute("aria-pressed", "false");

    await user.click(remove);

    expect(remove).toHaveAttribute("aria-pressed", "true");
    expect(bar()).toHaveTextContent("지울 꼭짓점을 누르세요");

    engines[0]!.shape = OTHER_SQUARE;
    await user.click(within(bar()!).getByRole("button", { name: "편집 완료" }));

    expect(useZoneStore.getState().zones[0]?.geometry).toEqual(OTHER_SQUARE);
    expect(zoneFeatures(map)).toHaveLength(1);
    expect(screen.getByText("고친 모양을 저장했습니다.")).toBeInTheDocument();
  });

  it("지도를 만들지 못했으면 그리기와 모양 고치기 버튼을 두지 않는다", async () => {
    saveZone();
    useMapStore.setState({ fatalError: "지도를 만들 수 없습니다." });
    const user = userEvent.setup();
    render(<AppShell />);

    await user.click(toggle("개발 구역"));

    expect(zonePanel().queryByRole("button", { name: /그리기|모양 고치기/ })).not.toBeInTheDocument();
  });
});
