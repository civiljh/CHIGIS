import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { strayHangul } from "@/lib/address/testing";
import { makeGeorefResult } from "@/lib/georef/testing";
import { makeHistoryMap } from "@/lib/histmap/testing";
import { setLanguage } from "@/lib/i18n/language";
import { cellAt } from "@/lib/oldmap/grid";
import { fillColor, LAYER_IDS, SOURCE_IDS } from "@/lib/oldmap/overlay";
import { makeOldmapResult } from "@/lib/oldmap/testing";
import {
  addProtocol,
  FakeMap,
  FakeNavigationControl,
  FakeScaleControl,
  setWorkerUrl,
} from "@/test-utils/fake-maplibre";
import { jsonResponse } from "@/test-utils/fetch";
import type { LoadedMapLibre } from "./oldmap-map";
import { OldmapScreen } from "./oldmap-screen";

class ProjectingMap extends FakeMap {
  readonly setMinZoom = vi.fn();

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
const result = makeOldmapResult();

type Reply = () => Response | Promise<Response>;
interface Served {
  oldmap?: Reply;
  georef?: Reply;
  history?: Reply;
  style?: Reply;
}

function serve({ oldmap, georef, history, style }: Served = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = String(input);
    const language = (init?.headers as Record<string, string> | undefined)?.["Accept-Language"] === "en" ? "en" : "ko";
    if (url.includes("/api/v1/oldmap")) {
      return oldmap ? oldmap() : jsonResponse({ available: true, result: makeOldmapResult(language) });
    }
    if (url.includes("/api/v1/georef")) {
      return georef ? georef() : jsonResponse({ available: true, result: makeGeorefResult() });
    }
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
  const view = render(<OldmapScreen loadMaplibre={loadMaplibre} />);
  await screen.findByRole("heading", { level: 2, name: /시 전체|Whole city/ });
  await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
  const map = FakeMap.last as ProjectingMap;
  act(() => {
    map.emit("style.load");
    map.emit("idle");
  });
  return { ...view, user, map, fetchMock };
}

const section = (name: string) => screen.getByRole("region", { name });
const spot = () => within(section("누른 자리")).getByRole("status");
const pictureUrl = (map: FakeMap) => map.getSource("chigis-history")?.spec["url"] as string | undefined;

/** 누른 자리에 있는 칸 */
function under(map: FakeMap, properties: Record<string, number> | null): void {
  map.queryRenderedFeatures.mockImplementation(() => (properties ? [{ properties }] : []));
}
const clickMap = (map: FakeMap) => act(() => map.emit("click", { lngLat: { lng: 129.2247, lat: 35.8562 } }));

beforeEach(() => {
  FakeMap.reset();
});

describe("상태별 화면", () => {
  it("불러오는 동안 안내와 함께 알린다", () => {
    serve({ oldmap: () => new Promise<Response>(() => undefined) });
    render(<OldmapScreen loadMaplibre={loadMaplibre} />);

    expect(screen.getByRole("heading", { level: 1, name: "옛 지도에서 읽은 땅 쓰임" })).toBeInTheDocument();
    expect(screen.getByText("불러오는 중입니다.")).toHaveAttribute("role", "status");
    expect(screen.getByText(/위험도 계산에는 쓰지 않습니다/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "지도로 돌아가기" })).toHaveAttribute("href", "/");
    expect(document.title).toBe("옛 지도에서 읽은 땅 쓰임 · CHIGIS");
  });

  it("아직 만들지 않았으면 실행할 명령을 알리고 지도를 만들지 않는다", async () => {
    serve({ oldmap: () => jsonResponse({ available: false, result: null }) });
    render(<OldmapScreen loadMaplibre={loadMaplibre} />);

    expect(await screen.findByText("python -m chigis.oldmap")).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveTextContent(
      "옛 지도를 읽은 결과를 아직 만들지 않았습니다. 서버에서 python -m chigis.oldmap을 실행하면 볼 수 있습니다.",
    );
    expect(FakeMap.instances).toHaveLength(0);
  });

  it("결과를 쓸 수 없으면 서버의 문장을 보인다", async () => {
    const error = { code: "data_not_ready", message: "시험용 안내: 결과를 다시 만드세요.", details: null };
    serve({ oldmap: () => jsonResponse({ error }, { status: 503 }) });
    render(<OldmapScreen loadMaplibre={loadMaplibre} />);

    expect(await screen.findByText("시험용 안내: 결과를 다시 만드세요.")).toBeInTheDocument();
  });

  it("연결하지 못하면 알리고 다시 시도한다", async () => {
    let connected = false;
    serve({
      oldmap: () => {
        if (!connected) throw new TypeError("offline");
        return jsonResponse({ available: true, result });
      },
    });
    const user = userEvent.setup();
    render(<OldmapScreen loadMaplibre={loadMaplibre} />);
    await screen.findByText("옛 지도를 읽은 결과를 불러오지 못했습니다.");

    connected = true;
    await user.click(screen.getByRole("button", { name: "옛 지도를 읽은 결과 다시 시도" }));

    expect(await screen.findByRole("heading", { level: 2, name: "시 전체" })).toBeInTheDocument();
  });

  it("지도 구성요소를 불러오지 못해도 패널의 글은 읽을 수 있다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    serve();
    render(<OldmapScreen loadMaplibre={() => Promise.reject(new Error("no webgl"))} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("패널의 표와 글은 그대로 볼 수 있습니다.");
    expect(section("얼마나 맞나")).toHaveTextContent("81곳");
  });

  it("배경지도를 쓸 수 없으면 알리고 칸은 그린다", async () => {
    serve({ style: () => jsonResponse({}, { status: 500 }) });
    render(<OldmapScreen loadMaplibre={loadMaplibre} />);
    await waitFor(() => expect(FakeMap.instances).toHaveLength(1));
    const map = FakeMap.last!;
    act(() => map.emit("style.load"));

    expect(await screen.findByText(/배경지도 서버에 연결할 수 없어/)).toBeInTheDocument();
    expect(map.getLayer(LAYER_IDS.land)).toBeDefined();
  });
});

describe("보기와 범례", () => {
  it("처음에는 옛 땅 쓰임만 보이고, 그림과 점은 꺼져 있다", async () => {
    const { map } = await open();

    expect(screen.getByRole("radio", { name: "옛 땅 쓰임" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "옛 지도 그림" })).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "기호 점 (줌 12부터 보임)" })).not.toBeChecked();
    expect(pictureUrl(map)).toBeUndefined();
    const legend = section("범례");
    for (const item of result.classes) {
      expect(legend).toHaveTextContent(item.name);
      expect(legend).toHaveTextContent(item.legend);
    }
    expect(legend).toHaveTextContent("11,111칸");
    expect(within(legend).getAllByText("시험 칸이 적어 판단하기 어려움")).toHaveLength(3);
    expect(legend).toHaveTextContent("흰 빗금: 확실함이 낮은 칸");
    expect([...legend.querySelectorAll("[data-swatch]")].map((node) => node.getAttribute("data-swatch"))).toEqual([
      "#d9ac55", "#6f9d00", "#d5419a", "#007554", "#a94300", "#4f8cec", "#c3ccd0",
    ]);
  });

  it("보는 지도를 바꾸면 지도의 색과 범례가 함께 바뀐다", async () => {
    const { user, map } = await open();

    await user.click(screen.getByRole("radio", { name: "지금의 땅" }));
    expect(map.getLayer(LAYER_IDS.land)!.paint!["fill-color"]).toEqual(fillColor(result, "now"));
    expect(section("범례")).toHaveTextContent("농경지");
    expect(section("범례")).not.toHaveTextContent("흰 빗금");

    await user.click(screen.getByRole("radio", { name: "변화" }));
    expect(map.getLayer(LAYER_IDS.land)!.paint!["fill-color"]).toEqual(fillColor(result, "change"));
    const legend = section("범례");
    expect(legend).toHaveTextContent("변화는 확실함이 '높음'인 칸만 보입니다.");
    expect(legend).toHaveTextContent("숲이 됨800칸");
    expect([...legend.querySelectorAll("[data-swatch]")].map((node) => node.getAttribute("data-swatch"))).toEqual([
      "#c3ccd0", "#007554", "#d5419a", "#d9ac55", "#a94300",
    ]);
  });

  it("기호 점을 켜면 보이는 기호만 범례에 적고, 멀리서는 확대하라고 알린다", async () => {
    const { user, map } = await open();

    await user.click(screen.getByRole("checkbox", { name: "기호 점 (줌 12부터 보임)" }));

    expect(map.getLayer(LAYER_IDS.symbols)!.layout).toMatchObject({ visibility: "visible" });
    expect(screen.getByText("지금은 멀어서 기호 점이 보이지 않습니다. 지도를 더 확대하세요.")).toBeInTheDocument();
    const legend = section("범례");
    expect(legend).toHaveTextContent("작은 소나무300곳 찾음");
    expect(legend).not.toHaveTextContent("활엽수");
    expect(legend).not.toHaveTextContent("12곳 찾음");

    act(() => {
      map.zoom = 12.5;
      map.emit("move");
    });
    expect(screen.queryByText(/지금은 멀어서/)).not.toBeInTheDocument();
  });
});

describe("옛 지도 그림", () => {
  it("시험판의 타일을 쓰고, 끄면 지운다", async () => {
    const { user, map } = await open();

    await user.click(screen.getByRole("checkbox", { name: "옛 지도 그림" }));
    await waitFor(() => expect(pictureUrl(map)).toContain("/tiles/georef.pmtiles?v="));
    expect(screen.queryByText("그림과 칸이 수십 m 어긋나 보일 수 있습니다.")).not.toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "옛 지도 그림 불투명도" })).toHaveValue("60");

    await user.click(screen.getByRole("checkbox", { name: "옛 지도 그림" }));
    expect(map.getSource("chigis-history")).toBeUndefined();
  });

  it.each([
    ["없으면", () => jsonResponse({ available: false, result: null })],
    ["받지 못하면", () => jsonResponse({}, { status: 500 })],
  ])("시험판의 결과가 %s 지금 방식의 그림을 쓰고 어긋날 수 있다고 적는다", async (_, georef) => {
    const { user, map } = await open({ georef });

    await user.click(screen.getByRole("checkbox", { name: "옛 지도 그림" }));

    expect(await screen.findByText("그림과 칸이 수십 m 어긋나 보일 수 있습니다.")).toBeInTheDocument();
    expect(pictureUrl(map)).toContain("/tiles/history.pmtiles");
  });

  it("그림이 둘 다 없으면 그렇게 알린다", async () => {
    const { user } = await open({
      georef: () => jsonResponse({ available: false, result: null }),
      history: () => jsonResponse({ available: false, map: null }),
    });
    await user.click(screen.getByRole("checkbox", { name: "옛 지도 그림" }));

    expect(await screen.findByText(/옛 지도 그림을 서버에서 만들지 않아/)).toBeInTheDocument();
  });

  it("지도 파일을 받지 못하면 알리고 다시 받는다", async () => {
    const { user, map } = await open();
    const before = map.getSource(SOURCE_IDS.land);

    act(() => map.emit("error", { sourceId: SOURCE_IDS.land }));
    expect(screen.getByText("땅 쓰임 지도의 일부를 불러오지 못했습니다.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "땅 쓰임 지도 다시 받기" }));

    expect(screen.queryByText("땅 쓰임 지도의 일부를 불러오지 못했습니다.")).not.toBeInTheDocument();
    expect(map.getSource(SOURCE_IDS.land)).not.toBe(before);
  });
});

describe("시 전체와 얼마나 맞나", () => {
  it("무작위 칸의 비율과 90% 범위를 표로 읽고, 30곳 미만은 칸 수만 적는다", async () => {
    await open();
    const city = section("시 전체");

    expect(city).toHaveTextContent("AI가 읽은 무작위 칸 260곳으로 쟀습니다.");
    expect(city).toHaveTextContent("231곳");
    expect(city).toHaveTextContent("57곳은 둘 이상으로 읽을 수 있었습니다.");
    const old = within(city).getByRole("table", { name: "옛 땅 쓰임의 비율" });
    expect(within(old).getByRole("row", { name: /황무지/ })).toHaveTextContent("42% (37–48)");
    expect(within(old).getByRole("row", { name: /밭·뜰/ })).toHaveTextContent("4% (2–6)");

    const captions = within(city).getAllByRole("table").map((table) => table.querySelector("caption")!.textContent);
    expect(captions.slice(1)).toEqual(["옛 쓰임이 황무지인 칸 98곳", "옛 쓰임이 숲인 칸 70곳", "옛 쓰임이 논인 칸 40곳"]);
    const waste = within(city).getByRole("table", { name: "옛 쓰임이 황무지인 칸 98곳" });
    expect(within(waste).getByRole("row", { name: /숲/ })).toHaveTextContent("92% (86–95)");
    expect([...city.querySelectorAll("[data-counts-only]")].map((node) => node.textContent)).toEqual([
      "옛 쓰임이 마을인 칸 12곳숲 3칸, 농경지 4칸, 시가지 5칸, 물 0칸, 그 밖 0칸",
      "옛 쓰임이 밭·뜰인 칸 9곳숲 2칸, 농경지 3칸, 시가지 4칸, 물 0칸, 그 밖 0칸",
      "옛 쓰임이 모래·물가인 칸 2곳숲 1칸, 농경지 0칸, 시가지 0칸, 물 1칸, 그 밖 0칸",
    ]);
    for (const bar of city.querySelectorAll("[data-bar]")) expect(bar).toHaveAttribute("aria-hidden", "true");
  });

  it("시험 결과의 문장과 기준선, 확실함 세 단계를 접지 않고 보인다", async () => {
    const { user } = await open();
    const test = section("얼마나 맞나");

    expect(test).toHaveTextContent(
      "시험 칸 96곳 가운데 81곳(84.4%, 90% 범위 77.2–89.6)에서 AI가 그림만 보고 읽은 것과 같았습니다.",
    );
    expect(test).toHaveTextContent("시험 칸 100곳 가운데 4곳은 읽지 못해 뺐습니다.");
    expect(within(test).getByRole("row", { name: /지형만 쓴 분류기/ })).toHaveTextContent("50.0% (42.3–57.7)");
    expect(within(test).getByRole("row", { name: /가장 흔한 종류/ })).toHaveTextContent("40.0% (32.7–48.0)");
    const levels = within(test).getByRole("table", { name: "확실함 세 단계" });
    expect(within(levels).getAllByRole("row").slice(1).map((row) => row.textContent)).toEqual(["낮음1320", "보통2630", "높음4246"]);
    expect(test).not.toHaveTextContent("정확도");

    expect(within(test).queryByRole("table", { name: /줄은 AI가 읽은 라벨/ })).not.toBeInTheDocument();
    await user.click(within(test).getByRole("button", { name: "혼동표" }));
    const matrix = within(test).getByRole("table", { name: /줄은 AI가 읽은 라벨/ });
    expect(within(matrix).getByRole("row", { name: /^숲/ })).toHaveTextContent("숲0002530");
    await user.click(within(test).getByRole("button", { name: "기호별 결과" }));
    const symbols = within(within(test).getByRole("group", { name: "기호별 결과" })).getByRole("table");
    expect(within(symbols).getByRole("row", { name: /활엽수/ })).toHaveTextContent("라벨이 적어 판단하지 않음");
    expect(within(symbols).getByRole("row", { name: /^논/ })).toHaveTextContent("90.0% (82.1–95.5)");
  });

  it("알아 둘 것, 라벨을 읽은 이, 모형, 출처, 이용 조건을 적는다", async () => {
    await open();
    const about = section("알아 둘 것과 출처");
    for (const note of result.notes) expect(about).toHaveTextContent(note);
    expect(about).toHaveTextContent("AI가 읽었습니다. 전문가의 검수를 받지 않았습니다.");
    expect(about).toHaveTextContent("test-model-1 (가중치 12,345개)");
    expect(about).toHaveTextContent("시험용 옛 지도 출처");
    expect(about).toHaveTextContent("시험용 이용 조건");
  });
});

describe("누른 자리", () => {
  it("지도를 누르면 그 칸의 값을 적고 테두리를 그린다", async () => {
    const { map } = await open();
    expect(spot()).toHaveTextContent("지도의 칸을 누르면 그 칸의 값을 적습니다.");
    under(map, { k: 4, l: 3, n: 0, c: 1 });

    clickMap(map);

    expect([...spot().querySelectorAll("dd")].map((node) => node.textContent)).toEqual(["황무지", "높음", "숲", "숲이 됨"]);
    const data = map.getSource(SOURCE_IDS.picked)!.data as { features: { geometry: { coordinates: unknown } }[] };
    expect(data.features[0]!.geometry.coordinates).toEqual([cellAt([129.2247, 35.8562]).ring]);
  });

  it("`c`가 없으면 '그대로'가 아니라 판단하지 않았다고 적고, '그대로'(0)는 그대로 적는다", async () => {
    const { map } = await open();
    under(map, { k: 0, l: 1, n: 1 });
    clickMap(map);
    expect(spot()).toHaveTextContent("확실함이 '높음'이 아니어서 변화를 판단하지 않습니다.");
    expect(spot()).not.toHaveTextContent("그대로");

    under(map, { k: 0, l: 3, n: 1, c: 0 });
    clickMap(map);
    expect(spot()).toHaveTextContent("그대로");
  });

  it("칸이 없으면 없다고, 받는 중이면 기다리라고 적고 테두리를 지운다", async () => {
    const { map } = await open();
    under(map, null);
    clickMap(map);
    expect(spot()).toHaveTextContent("이 자리에는 옛 지도에서 읽은 칸이 없습니다.");
    expect((map.getSource(SOURCE_IDS.picked)!.data as { features: unknown[] }).features).toEqual([]);

    map.loadingSources.add(SOURCE_IDS.land);
    clickMap(map);
    expect(spot()).toHaveTextContent("땅 쓰임 지도를 불러오는 중입니다.");
  });

  it("단추로 지도 가운데 칸을 본다", async () => {
    const { user, map } = await open();
    under(map, { k: 3, l: 2, n: 0 });

    await user.click(screen.getByRole("button", { name: "지도 가운데 칸 보기" }));

    expect(spot()).toHaveTextContent("숲");
    expect(spot()).toHaveTextContent("보통");
  });
});

describe("언어", () => {
  it("영어 화면에는 한글이 남지 않고, 바꿔도 지도와 누른 칸이 남는다", async () => {
    const { user, map, container } = await open();
    under(map, { k: 4, l: 3, n: 0, c: 1 });
    clickMap(map);

    await user.click(screen.getByRole("switch"));

    expect(await screen.findByRole("heading", { level: 1, name: "Land use read from the 1936 map" })).toBeInTheDocument();
    await waitFor(() => expect(section("Selected cell")).toHaveTextContent("Wasteland"));
    expect(section("How well it matches")).toHaveTextContent(
      "In 81 of 96 test cells (84.4%, 90% range 77.2–89.6), the map matched what AI read from the image alone.",
    );
    await user.click(screen.getByRole("button", { name: "Confusion table" }));
    await user.click(screen.getByRole("button", { name: "Results by symbol" }));
    await user.click(screen.getByRole("checkbox", { name: "Old map image" }));
    for (const radio of ["Change", "Present land", "Old land use"]) {
      await user.click(screen.getByRole("radio", { name: radio }));
      expect(strayHangul(container)).toEqual([]);
    }
    expect(document.title).toBe("Land use read from the 1936 map · CHIGIS");
    expect(FakeMap.instances).toHaveLength(1);
    expect(container).not.toHaveTextContent(/accura|probabilit/i);
    act(() => setLanguage("ko"));
  });
});
