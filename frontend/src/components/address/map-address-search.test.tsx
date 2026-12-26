import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MapAddressSearch } from "@/components/address/map-address-search";
import { useAddressStore } from "@/lib/address/store";
import { makeMatch, makeMatches, makeResponse, POINT, strayHangul } from "@/lib/address/testing";
import type { PlaceBasis } from "@/lib/api/addresses";
import { setLanguage } from "@/lib/i18n/language";
import { clearSelection, selectCell } from "@/lib/selection";
import { initialMapState, useMapStore } from "@/lib/store";
import { initialDrawState, useDrawStore } from "@/lib/zone/draw-store";
import { makeCell } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { installMatchMedia } from "@/test-utils/match-media";

const SEARCH = "/api/v1/addresses/search";
const CELLS = "/api/v1/cells/";

beforeEach(() => {
  clearSelection();
  useMapStore.setState(initialMapState);
  useDrawStore.setState(initialDrawState());
  useAddressStore.setState({ choice: null });
});

afterEach(() => setLanguage("ko"));

/** 넓은 화면(1440)이나 좁은 화면(390)에서, 근거가 `basis`인 주소 하나를 돌려주는 서버 */
function setup(basis: PlaceBasis = "shops", width = 1440, response = makeResponse({ matches: [makeMatch(basis)] })) {
  installMatchMedia(width);
  const fetchMock = stubFetch({ [SEARCH]: () => jsonResponse(response), [CELLS]: () => jsonResponse(makeCell()) });
  const view = render(<MapAddressSearch />);
  return { ...view, fetchMock, user: userEvent.setup() };
}

const input = () => screen.getByRole("textbox", { name: "주소로 찾기" });
const card = () => screen.getByRole("region", { name: "고른 주소" });
const queryCard = () => screen.queryByRole("region", { name: "고른 주소" });
const viewCell = () => screen.queryByRole("button", { name: "이 자리의 격자 보기" });
const cellRequests = (fetchMock: ReturnType<typeof stubFetch>) =>
  fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => url.includes(CELLS));
const SELECTED = "표시한 자리의 격자를 골랐습니다. 건물이 다른 격자에 있으면 지도에서 누르세요.";

async function searchFor(user: ReturnType<typeof userEvent.setup>) {
  await user.type(input(), "시험로 14-2{Enter}");
  await screen.findByRole("region", { name: "고른 주소" });
}

describe("고른 주소의 카드", () => {
  it.each([
    ["entrance", ["건물 출입구의 좌표입니다."]],
    ["shops", ["이 건물에 있는 가게의 좌표로 찍은 자리입니다. 실제 건물은 대개 원(100m) 안에 있습니다."]],
    ["same_number", ["번호가 같은 이웃 건물로 어림한 자리입니다."]],
    ["road_shape", ["도로 모양과 번호로 어림한 자리입니다."]],
    ["neighbours", ["앞뒤 번호의 건물로 어림한 자리입니다."]],
    ["lots", ["지번이 가까운 건물로 어림한 자리입니다."]],
    ["town", ["이 주소의 자리는 모릅니다. 가상동의 대략적인 범위를 보입니다."]],
    ["district", ["이 주소의 자리는 모릅니다. 가상읍의 대략적인 범위를 보입니다."]],
    ["withheld", ["위치를 공개하지 않는 건물입니다. 가상동의 대략적인 범위를 보입니다."]],
  ] as const)("근거 %s의 문장을 적는다", async (basis, sentences) => {
    const { user } = setup(basis);

    await searchFor(user);

    for (const sentence of sentences) expect(within(card()).getByText(sentence)).toBeInTheDocument();
    expect(within(card()).getByRole("heading", { name: "시험로 14-2" })).toHaveAttribute("lang", "ko");
    expect(within(card()).getByText("시험빌딩")).toBeInTheDocument();
    expect(card()).toHaveTextContent("지번 가상동 12-3");
  });

  it.each(["same_number", "road_shape", "neighbours", "lots"] as const)(
    "어림한 자리(%s)는 원의 크기와 격자를 보는 법을 덧붙인다",
    async (basis) => {
      const { user } = setup(basis);

      await searchFor(user);

      expect(
        within(card()).getByText("실제 건물은 대개 원(150m) 안에 있습니다. 지도에서 건물을 찾아 누르면 그 격자를 봅니다."),
      ).toBeInTheDocument();
    },
  );

  it.each(["entrance", "shops"] as const)("넓은 화면에서 %s 주소는 그 자리의 격자를 함께 고른다", async (basis) => {
    const { user, fetchMock } = setup(basis);

    await searchFor(user);

    expect(await within(card()).findByText(SELECTED)).toBeInTheDocument();
    expect(cellRequests(fetchMock)).toEqual([`/api/v1/cells/at?lon=${POINT.lon}&lat=${POINT.lat}`]);
    expect(viewCell()).not.toBeInTheDocument();
  });

  it.each(["road_shape", "lots", "town", "district", "withheld"] as const)(
    "%s 주소는 격자를 고르지 않고 단추도 두지 않는다",
    async (basis) => {
      const { user, fetchMock } = setup(basis);

      await searchFor(user);

      expect(cellRequests(fetchMock)).toEqual([]);
      expect(viewCell()).not.toBeInTheDocument();
      expect(within(card()).queryByText(SELECTED)).not.toBeInTheDocument();
    },
  );

  it.each(["entrance", "shops"] as const)(
    "좁은 화면에서 %s 주소는 저절로 고르지 않고 단추를 눌러 고른다",
    async (basis) => {
      const { user, fetchMock } = setup(basis, 390);

      await searchFor(user);
      expect(cellRequests(fetchMock)).toEqual([]);
      expect(within(card()).queryByText(SELECTED)).not.toBeInTheDocument();

      await user.click(viewCell()!);

      expect(await within(card()).findByText(SELECTED)).toBeInTheDocument();
      expect(cellRequests(fetchMock)).toHaveLength(1);
      expect(useMapStore.getState().panels.cell).toBe(true);
      expect(viewCell()).not.toBeInTheDocument();
      expect(within(card()).getByRole("heading")).toHaveFocus();
    },
  );

  it("다른 격자를 고르면 골랐다는 말은 사라지고 단추가 돌아온다", async () => {
    const { user } = setup("shops");
    await searchFor(user);
    await within(card()).findByText(SELECTED);

    await act(() => selectCell({ lon: 129.3, lat: 35.9 }));

    expect(within(card()).queryByText(SELECTED)).not.toBeInTheDocument();
    expect(viewCell()).toBeInTheDocument();
  });

  it("분석하지 않은 곳(수면)이면 골랐다고 말하지 않는다", async () => {
    installMatchMedia(1440);
    stubFetch({
      [SEARCH]: () => jsonResponse(makeResponse()),
      [CELLS]: () =>
        jsonResponse(
          { error: { code: "water_cell", message: "수면이라 분석하지 않은 위치입니다.", details: null } },
          { status: 404 },
        ),
    });
    render(<MapAddressSearch />);
    const user = userEvent.setup();

    await searchFor(user);
    await vi.waitFor(() => expect(useMapStore.getState().selection.status).toBe("notice"));

    expect(within(card()).queryByText(SELECTED)).not.toBeInTheDocument();
    expect(viewCell()).not.toBeInTheDocument();
  });

  it("관련 지번으로 찾아 바로 골랐으면 카드에도 그 지번을 적는다", async () => {
    const response = makeResponse({ matches: [makeMatch("shops", { matched_lot: "가상동 12-4" })] });
    const { user } = setup("shops", 1440, response);

    await searchFor(user);

    expect(card()).toHaveTextContent("지번 가상동 12-3");
    expect(card()).toHaveTextContent("관련 지번 가상동 12-4");
  });

  it("고르면 그 범위로 지도를 옮기고 표시할 주소를 기억한다", async () => {
    const { user } = setup("town");

    await searchFor(user);

    expect(useMapStore.getState().boundsRequest?.bounds).toEqual([129.19, 35.79, 129.21, 35.81]);
    expect(useAddressStore.getState().choice).toMatchObject({ from: "map" });
  });
});

describe("초점과 지우기", () => {
  it("하나뿐이라 바로 고르면 초점이 카드 제목으로 간다", async () => {
    const { user } = setup("shops");

    await searchFor(user);

    expect(within(card()).getByRole("heading", { name: "시험로 14-2" })).toHaveFocus();
  });

  it("목록에서 고르면 초점이 카드 제목으로, '지우기'를 누르면 칸으로 간다", async () => {
    const matches = makeMatches(2, "road_shape");
    const { user } = setup("road_shape", 1440, makeResponse({ total: 2, matches }));
    await user.type(input(), "시험로{Enter}");
    await screen.findByRole("list", { name: "찾은 주소" });

    await user.tab();
    await user.tab();
    await user.tab();
    await user.keyboard("{Enter}");

    expect(within(card()).getByRole("heading", { name: "시험로 2" })).toHaveFocus();
    await user.tab();
    expect(within(card()).getByRole("button", { name: "지우기" })).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(queryCard()).not.toBeInTheDocument();
    expect(useAddressStore.getState().choice).toBeNull();
    expect(input()).toHaveFocus();
    expect(input()).toHaveValue("시험로");
  });

  it("같은 주소를 다시 찾아 골라도 초점이 카드 제목으로 온다", async () => {
    const { user } = setup("shops");
    await searchFor(user);
    input().focus();

    await user.keyboard("{Enter}");

    await vi.waitFor(() => expect(within(card()).getByRole("heading")).toHaveFocus());
  });

  it("카드가 있는 동안 다시 찾으면 결과를 먼저 보이고, Esc로 닫으면 카드가 돌아온다", async () => {
    const { user } = setup("shops");
    await searchFor(user);
    const response = makeResponse({ total: 2, matches: makeMatches(2) });
    stubFetch({ [SEARCH]: () => jsonResponse(response) });

    await user.type(input(), "{Enter}");
    await screen.findByRole("list", { name: "찾은 주소" });
    expect(queryCard()).not.toBeInTheDocument();

    await user.keyboard("{Escape}");

    expect(card()).toBeInTheDocument();
  });
});

describe("감추기와 함께 쓰기", () => {
  it("구역을 그리거나 고치는 동안에는 감추고, 적은 글자와 고른 주소는 남는다", async () => {
    const { user } = setup("shops");
    await searchFor(user);

    act(() => useDrawStore.setState({ session: { type: "draw", shape: "polygon" } }));

    expect(screen.getByTestId("map-address-search")).not.toBeVisible();
    act(() => useDrawStore.setState({ session: null }));
    expect(screen.getByTestId("map-address-search")).toBeVisible();
    expect(input()).toHaveValue("시험로 14-2");
    expect(card()).toBeInTheDocument();
  });

  it.each([
    ["그리기", { type: "draw", shape: "polygon" }],
    ["모양 고치기", { type: "edit", zoneId: "zone-1", deleting: false }],
  ] as const)("%s를 시작하면 찾는 중인 요청을 버려, 늦게 온 답이 지도를 옮기거나 격자를 고르지 않는다", async (_, session) => {
    installMatchMedia(1440);
    let answer: (response: Response) => void = () => undefined;
    const fetchMock = stubFetch({
      [SEARCH]: () => new Promise<Response>((resolve) => (answer = resolve)),
      [CELLS]: () => jsonResponse(makeCell()),
    });
    render(<MapAddressSearch />);
    const user = userEvent.setup();
    await user.type(input(), "시험로 14-2{Enter}");
    expect(screen.getByRole("status")).toHaveTextContent("찾는 중입니다.");

    act(() => useDrawStore.setState({ session }));
    await act(async () => answer(jsonResponse(makeResponse())));

    expect(fetchMock.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
    expect(useAddressStore.getState().choice).toBeNull();
    expect(useMapStore.getState().boundsRequest).toBeNull();
    expect(cellRequests(fetchMock)).toEqual([]);
    act(() => useDrawStore.setState({ session: null }));
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    expect(queryCard()).not.toBeInTheDocument();
    expect(input()).toHaveValue("시험로 14-2");
  });

  it("그리기를 시작하면 펼친 결과를 닫고, 고른 주소의 카드는 남는다", async () => {
    const { user } = setup("shops");
    await searchFor(user);
    stubFetch({ [SEARCH]: () => jsonResponse(makeResponse({ total: 2, matches: makeMatches(2) })) });
    input().focus();
    await user.keyboard("{Enter}");
    await screen.findByRole("list", { name: "찾은 주소" });

    act(() => useDrawStore.setState({ session: { type: "draw", shape: "polygon" } }));
    act(() => useDrawStore.setState({ session: null }));

    expect(screen.queryByRole("list", { name: "찾은 주소" })).not.toBeInTheDocument();
    expect(card()).toBeInTheDocument();
    expect(useAddressStore.getState().choice).toMatchObject({ match: { road_address: "시험로 14-2" } });
  });

  it("지도를 만들지 못하면 보이지 않는다", () => {
    setup();

    act(() => useMapStore.getState().setFatalError("지도를 표시할 수 없습니다."));

    expect(screen.queryByTestId("map-address-search")).not.toBeInTheDocument();
  });

  it("구역 칸에서 고르면 카드에 보이고, 펼친 결과는 닫으며 초점은 옮기지 않는다", async () => {
    const { user, fetchMock } = setup("shops", 1440, makeResponse({ total: 2, matches: makeMatches(2) }));
    await user.type(input(), "시험로{Enter}");
    await screen.findByRole("list", { name: "찾은 주소" });
    const other = document.body.appendChild(document.createElement("button"));
    other.focus();

    act(() => useAddressStore.getState().choose(makeMatch("shops"), "zone"));

    expect(screen.queryByRole("list", { name: "찾은 주소" })).not.toBeInTheDocument();
    expect(within(card()).getByRole("heading", { name: "시험로 14-2" })).not.toHaveFocus();
    expect(other).toHaveFocus();
    // 여기서 고른 것이 아니므로 격자는 고르지 않는다. 볼 수 있게 단추를 둔다.
    expect(cellRequests(fetchMock)).toEqual([]);
    expect(viewCell()).toBeInTheDocument();
    other.remove();
  });
});

describe("언어", () => {
  it("언어를 바꾸면 카드가 그 자리에서 바뀌고 고른 주소와 적은 글자가 남는다", async () => {
    const { user, container } = setup("road_shape");
    await searchFor(user);

    act(() => setLanguage("en"));

    const english = screen.getByRole("region", { name: "Selected address" });
    expect(within(english).getByText("Estimated from the road line and the building number.")).toBeInTheDocument();
    expect(
      within(english).getByText(
        "The building is usually inside the 150 m circle. Find it on the map and click it to see that cell.",
      ),
    ).toBeInTheDocument();
    expect(within(english).getByRole("button", { name: "Clear" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Find by address" })).toHaveValue("시험로 14-2");
    expect(strayHangul(container)).toEqual([]);
  });

  it.each(["town", "district", "withheld"] as const)("영어의 %s 카드는 이름만 한국어로 둔다", async (basis) => {
    setLanguage("en");
    const { user, container } = setup(basis);
    await user.type(screen.getByRole("textbox", { name: "Find by address" }), "시험{Enter}");
    const region = await screen.findByRole("region", { name: "Selected address" });

    expect(region).toHaveTextContent(/approximate extent of 가상(동|읍)\./);
    expect(strayHangul(container)).toEqual([]);
  });

  it("영어의 격자 문장과 단추", async () => {
    setLanguage("en");
    const { user, container } = setup("shops", 390);
    await user.type(screen.getByRole("textbox", { name: "Find by address" }), "시험{Enter}");
    await screen.findByRole("region", { name: "Selected address" });

    await user.click(screen.getByRole("button", { name: "View this cell" }));

    expect(
      await screen.findByText("The cell at the mark is selected. If the building is in another cell, click it on the map."),
    ).toBeInTheDocument();
    expect(strayHangul(container)).toEqual([]);
  });
});

describe("남기지 않기", () => {
  it("고른 주소를 저장소, 주소창, 콘솔에 남기지 않는다", async () => {
    const spies = (["log", "info", "warn", "error", "debug"] as const).map((level) =>
      vi.spyOn(console, level).mockImplementation(() => undefined),
    );
    const stored = vi.spyOn(Storage.prototype, "setItem");
    const before = window.location.href;
    const { user } = setup("shops");

    await searchFor(user);
    await within(card()).findByText(SELECTED);

    expect(spies.flatMap((spy) => spy.mock.calls)).toEqual([]);
    expect(stored).not.toHaveBeenCalled();
    expect(window.location.href).toBe(before);
  });
});
