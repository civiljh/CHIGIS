import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { strayHangul } from "@/lib/address/testing";
import type { FitRequest } from "@/lib/api/georef";
import { forgetEdits } from "@/lib/georef/kept-edits";
import { makeFitResult, makeGeorefResult } from "@/lib/georef/testing";
import { LAYER_IDS, sourceId } from "@/lib/georef/overlay";
import { makeHistoryMap } from "@/lib/histmap/testing";
import { setLanguage } from "@/lib/i18n/language";
import { downloadFile } from "@/lib/zone/geojson/download";
import {
  addProtocol,
  FakeMap,
  FakeNavigationControl,
  FakeScaleControl,
  setWorkerUrl,
} from "@/test-utils/fake-maplibre";
import { jsonResponse } from "@/test-utils/fetch";
import type { LoadedMapLibre } from "./georef-map";
import { GeorefScreen } from "./georef-screen";

vi.mock("@/lib/zone/geojson/download", () => ({ downloadFile: vi.fn() }));

/** 화면 좌표: 가운데가 (400, 300)이고 0.001°가 1px */
class ProjectingMap extends FakeMap {
  project([lng, lat]: [number, number]): { x: number; y: number } {
    return { x: 400 + (lng - this.center.lng) * 1000, y: 300 - (lat - this.center.lat) * 1000 };
  }
}

const fakeModule = {
  Map: ProjectingMap,
  NavigationControl: FakeNavigationControl,
  ScaleControl: FakeScaleControl,
  setWorkerUrl,
  addProtocol,
} as unknown as LoadedMapLibre;
const loadMaplibre = async (): Promise<LoadedMapLibre> => fakeModule;

const STYLE = { version: 8, sources: {}, layers: [{ id: "bg", type: "background" }] };
const result = makeGeorefResult();

type Handler = (body: FitRequest) => Response | Promise<Response>;
interface Served {
  georef?: () => Response | Promise<Response>;
  history?: () => Response | Promise<Response>;
  fit?: Handler;
  /** 배경지도 스타일 */
  style?: () => Response;
}

function serve({ georef, history, fit, style }: Served = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = String(input);
    if (url.includes("/api/v1/georef/fit")) {
      const body = JSON.parse(String(init?.body)) as FitRequest;
      return fit ? fit(body) : jsonResponse(makeFitResult(body));
    }
    if (url.includes("/api/v1/georef")) return georef ? georef() : jsonResponse({ available: true, result });
    if (url.includes("/api/v1/history-map")) {
      return history ? history() : jsonResponse({ available: true, map: makeHistoryMap() });
    }
    if (url.includes("styles/positron")) return style ? style() : jsonResponse(STYLE);
    throw new TypeError(`연결할 수 없음: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** 결과가 있는 화면을 열고 지도가 한가해질 때까지 */
async function open(served: Served = {}) {
  const fetchMock = serve(served);
  const user = userEvent.setup();
  const view = render(<GeorefScreen loadMaplibre={loadMaplibre} />);
  await screen.findByRole("table", { name: /봉우리|peaks/ });
  await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
  const map = FakeMap.last as ProjectingMap;
  act(() => {
    map.emit("style.load");
    map.emit("idle");
  });
  return { ...view, user, map, fetchMock };
}

const sourceUrl = (map: FakeMap) => map.getSource("chigis-history")?.spec["url"] as string | undefined;
const data = (map: FakeMap, name: Parameters<typeof sourceId>[0]) =>
  map.getSource(sourceId(name))!.data as { features: { properties: Record<string, unknown> }[] };

type Feature = { layer: { id: string }; properties: Record<string, unknown>; geometry: unknown };
const feature = (layer: string, properties: Record<string, unknown>, coordinates: [number, number]): Feature => ({
  layer: { id: layer },
  properties,
  geometry: { type: "Point", coordinates },
});

/** 누른 자리에 있는 것. 가짜 지도는 층을 거르지 않으므로 여기서 거른다. */
function under(map: FakeMap, ...features: Feature[]): void {
  map.queryRenderedFeatures.mockImplementation((_, options) =>
    features.filter((item) => (options as { layers: string[] }).layers.includes(item.layer.id)),
  );
}

const clickMap = (map: FakeMap, lng: number, lat: number) => act(() => map.emit("click", { lngLat: { lng, lat } }));

async function startEditing(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "기준점 고치기" }));
  await user.click(screen.getByRole("button", { name: "고치기 시작" }));
}

const pointRows = () => within(screen.getByRole("table", { name: "기준점 목록" })).getAllByRole("row").slice(1);
const fitBodies = (fetchMock: ReturnType<typeof vi.fn>): FitRequest[] =>
  fetchMock.mock.calls
    .filter(([url]) => String(url).includes("/georef/fit"))
    .map(([, init]) => JSON.parse(String((init as RequestInit).body)) as FitRequest);

beforeEach(() => {
  FakeMap.reset();
  forgetEdits();
  vi.mocked(downloadFile).mockClear();
});

afterEach(() => vi.unstubAllGlobals());

describe("상태", () => {
  it("받는 동안", () => {
    serve({ georef: () => new Promise<Response>(() => undefined) });
    render(<GeorefScreen loadMaplibre={loadMaplibre} />);
    expect(screen.getByRole("heading", { level: 1, name: "옛 지도 위치 맞춤 (시험판)" })).toBeInTheDocument();
    expect(screen.getByText("불러오는 중입니다.")).toHaveAttribute("role", "status");
    expect(screen.getByRole("link", { name: "지도로 돌아가기" })).toHaveAttribute("href", "/");
  });

  it("만들지 않았으면 만드는 방법을 알리고 지도를 만들지 않는다", async () => {
    serve({ georef: () => jsonResponse({ available: false, result: null }) });
    render(<GeorefScreen loadMaplibre={loadMaplibre} />);
    expect(await screen.findByText("python -m chigis.georef")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent(
      "자동 위치 맞춤 결과를 아직 만들지 않았습니다. 서버에서 python -m chigis.georef를 실행하면 볼 수 있습니다.",
    );
    expect(FakeMap.instances).toHaveLength(0);
  });

  it("파일을 쓸 수 없으면(503) 서버의 문장", async () => {
    serve({
      georef: () =>
        jsonResponse({ error: { code: "data_not_ready", message: "맞춤 결과를 쓸 수 없습니다.", details: null } }, { status: 503 }),
    });
    render(<GeorefScreen loadMaplibre={loadMaplibre} />);
    expect(await screen.findByText("맞춤 결과를 쓸 수 없습니다.")).toBeInTheDocument();
  });

  it("연결하지 못하면 다시 시도한다", async () => {
    let calls = 0;
    serve({
      georef: () => {
        calls += 1;
        return calls === 1 ? Promise.reject(new TypeError("끊김")) : jsonResponse({ available: false, result: null });
      },
    });
    const user = userEvent.setup();
    render(<GeorefScreen loadMaplibre={loadMaplibre} />);
    await user.click(await screen.findByRole("button", { name: "자동 위치 맞춤 결과 다시 시도" }));
    expect(await screen.findByText("python -m chigis.georef")).toBeInTheDocument();
  });
});

describe("보기, 판정, 비교", () => {
  it("판정 문장과 표를 접지 않고 함께 보인다", async () => {
    await open();
    const verdict = screen.getByRole("region", { name: "판정" });
    expect(within(verdict).getByText(result.verification.statement)).toBeVisible();
    const table = within(verdict).getByRole("table", { name: "따로 고른 봉우리에서 잰 오차" });
    expect(table).toBeVisible();
    expect(table).toHaveTextContent("5곳(분명한 곳)");
    expect(table).toHaveTextContent("9곳(전체)");
    expect(within(table).getAllByRole("row")[2]).toHaveTextContent("중앙값29.1m17.7m");
    expect(within(verdict).queryByRole("button")).not.toBeInTheDocument();
  });

  it("처음은 지금 방식, 그림과 화살표만. 방법을 바꾸면 그림과 화살표가 바뀐다", async () => {
    const { user, map } = await open();
    expect(screen.getByRole("radio", { name: "지금 방식" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "옛 지도 그림" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "기준점의 어긋남(화살표)" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "확인 지점" })).not.toBeChecked();
    expect(screen.getByRole("slider", { name: "옛 지도 그림 불투명도" })).toHaveValue("70");
    await waitFor(() => expect(sourceUrl(map)).toContain("/tiles/history.pmtiles?v=0123456789ab"));
    expect(data(map, "arrows").features).toHaveLength(15);
    const before = data(map, "arrows");

    await user.click(screen.getByRole("radio", { name: "자동 맞춤 시험판" }));
    await waitFor(() => expect(sourceUrl(map)).toContain("/tiles/georef.pmtiles?v=aaaaaaaaaaaa"));
    expect(data(map, "arrows")).not.toEqual(before);

    await user.click(screen.getByRole("checkbox", { name: "옛 지도 그림" }));
    expect(sourceUrl(map)).toBeUndefined();
  });

  it("오차 지도와 확인 지점을 켜면 그리고 범례를 붙인다", async () => {
    const { user, map } = await open();
    expect(data(map, "cells").features).toEqual([]);
    await user.click(screen.getByRole("checkbox", { name: /오차 지도/ }));
    expect(data(map, "cells").features).toHaveLength(4);
    await user.click(screen.getByRole("checkbox", { name: "확인 지점" }));
    expect(data(map, "summits").features).toHaveLength(3);
    const legend = screen.getByRole("region", { name: "범례" });
    expect(legend).toHaveTextContent("화살표는 실제 어긋남의 20배");
    expect(legend).toHaveTextContent("10m 미만");
    expect(legend).toHaveTextContent("40m 이상");
    expect(legend).toHaveTextContent("모름(2km 안에 기준점 없음)");
  });

  it("확인 지점만 켜도 색 등급을 보인다. 그 색은 어긋남이 아니라 오차이고 '모름'은 오차 지도에만 있다", async () => {
    const { user } = await open();
    const legend = screen.getByRole("region", { name: "범례" });
    expect(legend).not.toHaveTextContent("10m 미만");
    await user.click(screen.getByRole("checkbox", { name: "확인 지점" }));
    expect(legend).toHaveTextContent("확인 지점의 색(따로 고른 봉우리에서 잰 오차)");
    expect(legend).toHaveTextContent("10m 미만");
    expect(legend).not.toHaveTextContent("자동 기준점과의 어긋남");
    expect(legend).not.toHaveTextContent("모름");
    await user.click(screen.getByRole("checkbox", { name: /오차 지도/ }));
    expect(legend).toHaveTextContent("색 등급(오차 지도는 자동 기준점과의 어긋남, 확인 지점은 오차)");
  });

  it("옛 지도 타일을 받지 못하면 알리고 다시 받는다", async () => {
    const { user, map } = await open();
    await waitFor(() => expect(sourceUrl(map)).toBeDefined());
    act(() => map.emit("error", { error: new Error("tile"), sourceId: "chigis-history" }));
    expect(screen.getByText("옛 지도 그림의 일부를 받지 못했습니다.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "옛 지도 그림 다시 받기" }));
    expect(screen.queryByText("옛 지도 그림의 일부를 받지 못했습니다.")).not.toBeInTheDocument();
    expect(sourceUrl(map)).toContain("/tiles/history.pmtiles");
  });

  it("배경지도를 쓸 수 없으면 단색 배경에서도 그림과 점을 그리고, 다시 시도할 수 있다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    let online = false;
    const { user, map } = await open({
      style: () => (online ? jsonResponse(STYLE) : jsonResponse({}, { status: 500 })),
    });
    expect(screen.getByText(/배경지도 서버에 연결할 수 없어 단색 배경으로 표시합니다/)).toBeInTheDocument();
    await waitFor(() => expect(sourceUrl(map)).toBeDefined());
    expect(data(map, "arrows").features.length).toBeGreaterThan(0);
    await startEditing(user);
    expect(data(map, "points").features).toHaveLength(6);

    online = true;
    await user.click(screen.getByRole("button", { name: "다시 시도" }));
    await waitFor(() => expect(screen.queryByText(/배경지도 서버에 연결할 수 없어/)).not.toBeInTheDocument());
    act(() => {
      map.emit("style.load");
      map.emit("idle");
    });
    // 배경지도를 바꿔 지워진 그림을 다시 넣는다.
    expect(sourceUrl(map)).toBeDefined();
    expect(data(map, "points").features).toHaveLength(6);
  });

  it("지도를 만들 수 없으면(WebGL 없음) 알리고 패널의 글과 표는 그대로 둔다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    FakeMap.failOnConstruct = new Error("WebGL을 쓸 수 없다");
    serve();
    render(<GeorefScreen loadMaplibre={loadMaplibre} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("패널의 표와 글은 그대로 볼 수 있습니다.");
    expect(screen.getByRole("table", { name: "따로 고른 봉우리에서 잰 오차" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "자동 기준점과의 어긋남(m)" })).toBeInTheDocument();
  });

  it("지금 방식 그림이 없으면 까닭을 알리고 나머지는 쓴다", async () => {
    const { user, map } = await open({ history: () => jsonResponse({ available: false, map: null }) });
    expect(await screen.findByText(/지금 방식의 옛 지도 그림을 서버에서 만들지 않아/)).toBeInTheDocument();
    expect(sourceUrl(map)).toBeUndefined();
    await user.click(screen.getByRole("radio", { name: "자동 맞춤 시험판" }));
    await waitFor(() => expect(sourceUrl(map)).toContain("/tiles/georef.pmtiles"));
  });

  it("지금 방식 그림의 정보를 받지 못하면 다시 시도한다", async () => {
    let calls = 0;
    const { user, map } = await open({
      history: () => {
        calls += 1;
        return calls === 1
          ? jsonResponse({ error: { code: "data_not_ready", message: "과거 지도를 쓸 수 없습니다.", details: null } }, { status: 503 })
          : jsonResponse({ available: true, map: makeHistoryMap() });
      },
    });
    expect(await screen.findByText("과거 지도를 쓸 수 없습니다.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "옛 지도 정보 다시 시도" }));
    await waitFor(() => expect(sourceUrl(map)).toContain("/tiles/history.pmtiles"));
  });

  it("일곱 변환을 전체와 도엽마다 보고, 시험판의 변환은 글로 표시한다", async () => {
    const { user } = await open();
    const table = screen.getByRole("table", { name: "자동 기준점과의 어긋남(m)" });
    expect(within(table).getAllByRole("row")).toHaveLength(8);
    expect(within(table).getByRole("rowheader", { name: /얇은 판 스플라인.*시험판/ })).toBeInTheDocument();
    expect(table).toHaveTextContent("16.3");
    await user.selectOptions(screen.getByRole("combobox", { name: "도엽" }), "test-sheet-4");
    expect(within(table).getByRole("row", { name: /3차 다항식/ })).toHaveTextContent("잴 수 없음");
    expect(screen.getByText("정확도가 아닙니다. 가까운 기준점을 빼고 맞춘 뒤 잰 값입니다.")).toBeInTheDocument();
  });

  it("누른 자리의 가장 위의 것을 두 방법 모두 적는다", async () => {
    const { user, map } = await open();
    const spot = screen.getByRole("region", { name: "누른 자리" });
    expect(spot).toHaveTextContent("지도를 누르면");
    under(map, feature(LAYER_IDS.points, { key: "1-01-01" }, [129.1, 35.92]));
    clickMap(map, 129.1, 35.92);
    expect(spot).toHaveTextContent("자동 기준점 1번 · 시험 도엽 1(試驗一)");
    expect(spot).toHaveTextContent("50.0m");
    expect(spot).toHaveTextContent("10.0m");

    await user.click(screen.getByRole("checkbox", { name: "확인 지점" }));
    under(map, feature(LAYER_IDS.summitsClear, { index: 0 }, [129.1062, 35.9049]));
    clickMap(map, 129.1062, 35.9049);
    expect(spot).toHaveTextContent("확인 지점(분명한 곳)");
    expect(spot).toHaveTextContent("인쇄된 높이: 295.4m");
    expect(spot).toHaveTextContent("45.5m");
    expect(spot).toHaveTextContent("8.2m");

    under(map, feature(LAYER_IDS.cells, { index: 2 }, [129.1, 35.93]));
    clickMap(map, 129.107, 35.926);
    expect(spot).toHaveTextContent("1km 칸");
    expect(spot).toHaveTextContent("모름");

    under(map);
    clickMap(map, 129.4, 35.8);
    expect(spot).toHaveTextContent("누른 곳에는 값이 없습니다.");
  });
});

describe("기준점 고치기", () => {
  it("도엽의 점만 보이고, 끄고 되돌리며, 고치는 동안은 지금 방식 그림만 본다", async () => {
    const { user, map } = await open();
    await user.click(screen.getByRole("radio", { name: "자동 맞춤 시험판" }));
    await startEditing(user);

    expect(screen.getByRole("radio", { name: "지금 방식" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "자동 맞춤 시험판" })).toBeDisabled();
    expect(screen.getByText(/고치는 동안에는 '지금 방식' 그림만/)).toBeInTheDocument();
    await waitFor(() => expect(sourceUrl(map)).toContain("/tiles/history.pmtiles"));
    expect(map.fitBounds).toHaveBeenCalled();
    expect(data(map, "points").features).toHaveLength(6);
    expect(screen.getByText("켜진 점 4개 / 전체 6개")).toBeInTheDocument();
    expect(pointRows()).toHaveLength(6);
    expect(pointRows()[4]).toHaveTextContent("자동으로 빠짐: 뚜렷하지 않음");
    expect(screen.queryByRole("region", { name: "누른 자리" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "1번 점 끄기" }));
    expect(screen.getByText("켜진 점 3개 / 전체 6개")).toBeInTheDocument();
    expect(pointRows()[0]).toHaveTextContent("끔");
    await user.click(screen.getByRole("button", { name: "되돌리기" }));
    expect(screen.getByText("켜진 점 4개 / 전체 6개")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "되돌리기" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "고치기 끝내기" }));
    expect(screen.getByRole("radio", { name: "자동 맞춤 시험판" })).toBeChecked();
    expect(screen.queryByRole("table", { name: "기준점 목록" })).not.toBeInTheDocument();
  });

  it("다시 계산하면 일곱 변환과 화살표, 옮겨지는 방향을 보이고, 고치면 오래된 결과가 된다", async () => {
    const { user, map, fetchMock } = await open();
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "1번 점 끄기" }));
    await user.click(screen.getByRole("button", { name: "다시 계산" }));

    const table = await screen.findByRole("table", { name: /다시 계산한 일곱 변환/ });
    const [body] = fitBodies(fetchMock);
    expect(body).toMatchObject({ sheet: "test-sheet-1", transform: "tps" });
    expect(body!.points).toHaveLength(3);
    expect(within(table).getByRole("row", { name: /3차 다항식/ })).toHaveTextContent("기준점이 20곳 이상 필요합니다");
    expect(within(table).getByRole("row", { name: /투영/ })).toHaveTextContent("교차검증을 잴 수 없음");
    expect(within(table).getByRole("row", { name: /얇은 판 스플라인/ })).toHaveTextContent("어긋남 가장 작음");
    expect(screen.getByText("어긋남이 가장 작은 변환:", { exact: false })).toHaveTextContent("얇은 판 스플라인");
    expect(data(map, "grid").features).toHaveLength(2);
    expect(pointRows()[1]).toHaveTextContent("18.0m");
    expect(screen.getByText("다시 계산해도 옛 지도 그림은 바뀌지 않습니다")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: "다시 계산에 쓸 변환" }), "affine");
    expect(screen.getByText("오래된 결과")).toBeInTheDocument();
    expect(data(map, "grid").features).toHaveLength(0);
    await user.selectOptions(screen.getByRole("combobox", { name: "다시 계산에 쓸 변환" }), "tps");
    expect(screen.queryByText("오래된 결과")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "2번 점 끄기" }));
    expect(screen.getByText("오래된 결과")).toBeInTheDocument();
  });

  it("켜진 점이 없으면 보내지 않고 까닭을 알린다", async () => {
    const { user } = await open();
    await startEditing(user);
    for (const number of [1, 2, 3, 4]) await user.click(screen.getByRole("button", { name: `${number}번 점 끄기` }));
    expect(screen.getByRole("button", { name: "다시 계산" })).toBeDisabled();
    expect(screen.getByText("켜진 기준점이 없습니다.")).toBeInTheDocument();
  });

  it("목록의 단추는 한 줄에만 Tab이 멈추고, 방향키로 줄을 옮긴다", async () => {
    const { user } = await open();
    await startEditing(user);
    const reachable = () =>
      pointRows().flatMap((row, at) =>
        within(row)
          .getAllByRole("button")
          .some((button) => button.tabIndex === 0)
          ? [at + 1]
          : [],
      );
    expect(reachable()).toEqual([1]);

    act(() => screen.getByRole("button", { name: "1번 점 지도에서 보기" }).focus());
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("button", { name: "2번 점 지도에서 보기" })).toHaveFocus();
    expect(reachable()).toEqual([2]);
    await user.keyboard("{End}");
    expect(screen.getByRole("button", { name: "6번 점 지도에서 보기" })).toHaveFocus();
    await user.keyboard("{Home}");
    expect(screen.getByRole("button", { name: "1번 점 지도에서 보기" })).toHaveFocus();
    await user.keyboard("{ArrowDown}{ArrowDown}");
    await user.tab();
    expect(screen.getByRole("button", { name: "3번 점 위치 고치기" })).toHaveFocus();
  });

  it("더하기를 시작하면 초점이 '지도 가운데로 정하기'로 가고, 그만두면 돌아온다", async () => {
    const { user } = await open();
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "기준점 더하기" }));
    expect(screen.getByRole("button", { name: "지도 가운데로 정하기" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "기준점 더하기" })).toHaveFocus();
  });

  it("422면 서버의 문장을 보이고 그 점을 고른다", async () => {
    const { user } = await open({
      fit: () =>
        jsonResponse(
          { error: { code: "georef_target_too_far", message: "옮긴 자리가 2km보다 멉니다.", details: { point: 1 } } },
          { status: 422 },
        ),
    });
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "다시 계산" }));
    expect(await screen.findByText("옮긴 자리가 2km보다 멉니다.")).toBeInTheDocument();
    expect(pointRows()[1]).toHaveAttribute("aria-current", "true");
    expect(screen.getByText("2번 점을 골랐습니다.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 계산 다시 시도" })).toBeEnabled();
  });

  it("429면 서버의 문장을 보이고 다시 계산을 또 누를 수 있다", async () => {
    const { user } = await open({
      fit: () =>
        jsonResponse(
          { error: { code: "too_many_requests", message: "시험용 안내: 잠시 뒤 다시 해 주세요.", details: null } },
          { status: 429 },
        ),
    });
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "다시 계산" }));

    expect(await screen.findByText("시험용 안내: 잠시 뒤 다시 해 주세요.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 계산" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "다시 계산 다시 시도" })).toBeEnabled();
  });

  it("경도와 위도를 적어 옮긴다. 지도 밖의 숫자는 받지 않는다", async () => {
    const { user } = await open();
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "2번 점 위치 고치기" }));
    const lon = screen.getByRole("textbox", { name: "경도" });
    expect(lon).toHaveFocus();
    expect(lon).toHaveValue("129.1300000");
    await user.clear(lon);
    await user.type(lon, "200");
    await user.click(screen.getByRole("button", { name: "적용" }));
    expect(screen.getByRole("alert")).toHaveTextContent("경도와 위도를 지도 안의 숫자로 적어 주세요.");
    await user.clear(lon);
    await user.type(lon, "129.131");
    await user.click(screen.getByRole("button", { name: "적용" }));
    expect(pointRows()[1]).toHaveTextContent("옮김");
    expect(screen.getByRole("button", { name: "2번 점 위치 고치기" })).toHaveFocus();
  });

  it("두 단계로 더하고, 다시 계산한 뒤에 QGIS 파일을 내려받는다", async () => {
    const { user, map } = await open();
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "기준점 더하기" }));
    expect(screen.getAllByText("① 옛 지도에서 알아볼 수 있는 곳을 누르세요").length).toBeGreaterThan(0);
    // 도엽 밖은 받지 않는다.
    clickMap(map, 129.4, 35.9);
    expect(screen.getAllByText("고치는 도엽 밖입니다. 도엽 안을 누르세요.").length).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: "지도 가운데로 정하기" }));
    expect(screen.getAllByText("② 그곳이 지금 지도에서 있어야 할 자리를 누르세요").length).toBeGreaterThan(0);
    expect(data(map, "pending").features).toHaveLength(1);
    clickMap(map, 129.2249, 35.8564);
    expect(screen.getByText("7번 점을 더했습니다.")).toBeInTheDocument();
    expect(pointRows()).toHaveLength(7);
    expect(pointRows()[6]).toHaveTextContent("더함");
    expect(data(map, "pending").features).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "기준점 파일 내려받기" }));
    expect(screen.getByText("더한 기준점은 '다시 계산'을 누른 뒤에 내려받을 수 있습니다.")).toBeInTheDocument();
    expect(downloadFile).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "다시 계산" }));
    await screen.findByRole("table", { name: /다시 계산한 일곱 변환/ });
    await user.click(screen.getByRole("button", { name: "기준점 파일 내려받기" }));
    expect(downloadFile).toHaveBeenCalledOnce();
    const [text, fileName] = vi.mocked(downloadFile).mock.calls[0]!;
    expect(fileName).toBe("test-sheet-1.jpg.points");
    const lines = text.trimEnd().split("\n");
    expect(lines).toHaveLength(2 + 7);
    expect(lines[1]).toBe("mapX,mapY,sourceX,sourceY,enable,dX,dY,residual");
    // 꺼져 있던 두 점은 enable 0
    expect(lines.slice(2).map((line) => line.split(",")[4])).toEqual(["1", "1", "1", "1", "0", "0", "1"]);
    expect(screen.getByText("test-sheet-1.jpg.points 파일을 내려받았습니다.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "더한 점 7번 지우기" }));
    expect(pointRows()).toHaveLength(6);
  });

  it("Esc로 더하기를 그만두고, 접으면 고치기를 끝내되 고친 것은 남는다", async () => {
    const { user } = await open();
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "1번 점 끄기" }));
    await user.click(screen.getByRole("button", { name: "기준점 더하기" }));
    await user.keyboard("{Escape}");
    expect(screen.queryByText("① 옛 지도에서 알아볼 수 있는 곳을 누르세요")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "기준점 고치기" }));
    expect(screen.queryByRole("table", { name: "기준점 목록" })).not.toBeInTheDocument();
    await startEditing(user);
    expect(screen.getByText("켜진 점 3개 / 전체 6개")).toBeInTheDocument();
  });

  it("지도에서 점을 누르면 고른다", async () => {
    const { user, map } = await open();
    await startEditing(user);
    under(map, feature(LAYER_IDS.points, { key: "1-01-03" }, [129.1, 35.89]));
    clickMap(map, 129.1, 35.89);
    expect(pointRows()[2]).toHaveAttribute("aria-current", "true");
    expect(data(map, "selected").features).toHaveLength(1);
  });
});

describe("언어", () => {
  it("영어 화면에는 lang=ko 밖의 한글이 없다", async () => {
    setLanguage("en");
    const { user, map } = await open();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Align the old map (trial)");
    expect(strayHangul(document.body)).toEqual([]);

    under(map, feature(LAYER_IDS.points, { key: "1-01-01" }, [129.1, 35.92]));
    clickMap(map, 129.1, 35.92);
    await user.click(screen.getByRole("checkbox", { name: /Error map/ }));
    await user.click(screen.getByRole("button", { name: "Edit control points" }));
    await user.click(screen.getByRole("button", { name: "Start editing" }));
    await user.click(screen.getByRole("button", { name: "Recalculate" }));
    await screen.findByRole("table", { name: /Seven transformations/ });
    expect(strayHangul(document.body)).toEqual([]);
  });

  it("언어를 바꿔도 고른 것, 고친 것, 다시 계산한 결과가 남는다", async () => {
    const { user, map, fetchMock } = await open();
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "1번 점 끄기" }));
    await user.click(screen.getByRole("button", { name: "다시 계산" }));
    await screen.findByRole("table", { name: /다시 계산한 일곱 변환/ });

    const moves = map.fitBounds.mock.calls.length;
    await user.click(screen.getByRole("switch"));
    expect(screen.getByText("3 of 6 points on")).toBeInTheDocument();
    expect(await screen.findByRole("table", { name: /Seven transformations/ })).toBeInTheDocument();
    expect(screen.queryByText("Out of date")).not.toBeInTheDocument();
    // 서버의 문장은 새 언어로 다시 받는다: 결과 파일과 보냈던 계산
    await waitFor(() => expect(fitBodies(fetchMock)).toHaveLength(2));
    expect(fitBodies(fetchMock)[1]).toEqual(fitBodies(fetchMock)[0]);
    const languages = fetchMock.mock.calls
      .filter(([url]) => String(url).includes("/api/v1/georef"))
      .map(([, init]) => new Headers((init as RequestInit).headers).get("accept-language"));
    expect(languages).toEqual(["ko", "ko", "en", "en"]);
    // 지도는 새로 만들지도 옮기지도 않는다.
    expect(FakeMap.instances).toHaveLength(1);
    expect(map.fitBounds).toHaveBeenCalledTimes(moves);
  });

  it("언어만 바꿔 다시 받은 답은 그 뒤의 실패 알림을 지우지 않는다", async () => {
    let calls = 0;
    const { user, fetchMock } = await open({
      fit: (body) => {
        calls += 1;
        return calls === 2
          ? jsonResponse(
              { error: { code: "georef_target_too_far", message: "옮긴 자리가 2km보다 멉니다.", details: { point: 1 } } },
              { status: 422 },
            )
          : jsonResponse(makeFitResult(body));
      },
    });
    await startEditing(user);
    await user.click(screen.getByRole("button", { name: "다시 계산" }));
    await screen.findByRole("table", { name: /다시 계산한 일곱 변환/ });
    await user.click(screen.getByRole("button", { name: "1번 점 끄기" }));
    await user.click(screen.getByRole("button", { name: "다시 계산" }));
    await screen.findByText("옮긴 자리가 2km보다 멉니다.");

    await user.click(screen.getByRole("switch"));
    await waitFor(() => expect(fitBodies(fetchMock)).toHaveLength(3));
    expect(await screen.findByRole("table", { name: /Seven transformations/ })).toBeInTheDocument();
    expect(screen.getByText("옮긴 자리가 2km보다 멉니다.")).toHaveAttribute("lang", "ko");
    expect(screen.getByText("Out of date")).toBeInTheDocument();
  });
});

describe("지도를 보러 다녀온 뒤", () => {
  const firstOff = () => screen.getByRole("button", { name: "1번 점 끄기" });

  it("고친 점이 남는다", async () => {
    const first = await open();
    await startEditing(first.user);
    await first.user.click(firstOff());
    const counted = screen.getByText(/^켜진 점 \d+개/).textContent;
    first.unmount();

    FakeMap.reset();
    const again = await open();
    await startEditing(again.user);

    expect(screen.getByText(/^켜진 점 \d+개/)).toHaveTextContent(counted!);
  });

  it("서버의 기준점이 달라졌으면 앞의 것을 쓰지 않는다", async () => {
    const first = await open();
    await startEditing(first.user);
    const before = screen.getByText(/^켜진 점 \d+개/).textContent;
    await first.user.click(firstOff());
    first.unmount();

    FakeMap.reset();
    const result = makeGeorefResult();
    const points = result.points.map((point) => ({ ...point, target: [point.target[0] + 0.001, point.target[1]] as const }));
    const again = await open({ georef: () => jsonResponse({ available: true, result: { ...result, points } }) });
    await startEditing(again.user);

    expect(screen.getByText(/^켜진 점 \d+개/)).toHaveTextContent(before!);
  });
});
