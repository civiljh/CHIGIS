/** 좌표로 만들기의 주소 칸. 좌표 입력 자체의 동작은 zone-panel.test.tsx에 있다. */
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CoordinateFields } from "@/components/zone/coordinate-form";
import { useAddressStore } from "@/lib/address/store";
import { makeMatch, makeResponse, makePlace, strayHangul } from "@/lib/address/testing";
import type { AddressMatch } from "@/lib/api/addresses";
import { setLanguage } from "@/lib/i18n/language";
import { clearSelection } from "@/lib/selection";
import { initialMapState, useMapStore } from "@/lib/store";
import { initialDrawState, useDrawStore } from "@/lib/zone/draw-store";
import { useZoneStore } from "@/lib/zone/store";
import { makeMeta } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const SEARCH = "/api/v1/addresses/search";

beforeEach(() => {
  useZoneStore.getState().reset();
  window.localStorage.clear();
  clearSelection();
  useMapStore.setState(initialMapState);
  useAddressStore.setState({ choice: null });
  useDrawStore.setState(initialDrawState());
});

afterEach(() => setLanguage("ko"));

function setup(match: AddressMatch = makeMatch("shops")) {
  const fetchMock = stubFetch({ [SEARCH]: () => jsonResponse(makeResponse({ matches: [match] })) });
  const onCreated = vi.fn();
  const getMapCenter = vi.fn(() => ({ lon: 129.3, lat: 35.9 }));
  useZoneStore.getState().load(window.localStorage);
  const view = render(
    <CoordinateFields bounds={makeMeta().study_area.bounds} getMapCenter={getMapCenter} full={false} onCreated={onCreated} />,
  );
  return { ...view, fetchMock, onCreated, user: userEvent.setup() };
}

const address = () => screen.getByRole("textbox", { name: "주소로 찾기" });
const lon = () => screen.getByLabelText("중심 경도");
const lat = () => screen.getByLabelText("중심 위도");
const nameCheckbox = () => screen.queryByRole("checkbox", { name: /구역 이름으로/ });
const zones = () => useZoneStore.getState().zones;
const FILLED = "‘시험로 14-2’의 자리로 채웠습니다.";

async function pick(user: ReturnType<typeof userEvent.setup>) {
  await user.type(address(), "시험로 14-2{Enter}");
  await vi.waitFor(() => expect(useAddressStore.getState().choice).not.toBeNull());
}

async function fillSize(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("가로(동서, m)"), "300");
  await user.type(screen.getByLabelText("세로(남북, m)"), "200");
}

const create = () => screen.getByRole("button", { name: "사각형 만들기" });

describe("화면을 다녀온 좌표 칸", () => {
  it("주소로 채운 알림과 이름 선택이 남아, 사각형의 이름이 달라지지 않는다", async () => {
    const { user, unmount } = setup();
    await pick(user);
    await fillSize(user);
    unmount();

    render(
      <CoordinateFields bounds={makeMeta().study_area.bounds} getMapCenter={() => null} full={false} onCreated={vi.fn()} />,
    );

    expect(screen.getByText(FILLED)).toBeInTheDocument();
    expect(nameCheckbox()).toBeChecked();
    await user.click(create());
    expect(zones().map((zone) => zone.name)).toEqual(["시험로 14-2"]);
  });
});

describe("좌표로 만들기의 주소 칸", () => {
  it("주소 칸은 form 밖, 좌표 칸 앞에 두어 자판의 차례가 보이는 차례와 같다", async () => {
    const { user } = setup();

    expect(document.querySelectorAll("form")).toHaveLength(1);
    expect(address().closest("form")).toBeNull();
    expect(address().compareDocumentPosition(lon()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    address().focus();
    await user.tab();
    expect(screen.getByRole("button", { name: "찾기" })).toHaveFocus();
    await user.tab();
    expect(lon()).toHaveFocus();
  });

  it.each(["shops", "entrance"] as const)("%s 주소는 좌표를 소수 여섯째 자리까지 채우고 알린다", async (basis) => {
    const { user, fetchMock } = setup(makeMatch(basis));

    await pick(user);

    expect(lon()).toHaveValue("129.200000");
    expect(lat()).toHaveValue("35.800000");
    const note = screen.getByText(FILLED, { exact: false });
    expect(note).toHaveTextContent(FILLED);
    expect(note).toHaveFocus();
    expect(nameCheckbox()).toBeChecked();
    expect(useAddressStore.getState().choice).toMatchObject({ from: "zone", match: { road_address: "시험로 14-2" } });
    expect(useMapStore.getState().boundsRequest?.bounds).toEqual([129.19834, 35.79865, 129.20166, 35.80135]);
    // 구역 칸에서는 격자를 고르지 않는다(구역 패널이 격자 패널로 바뀌지 않는다).
    expect(fetchMock.mock.calls.every(([url]) => !String(url).includes("/cells/"))).toBe(true);
    expect(useMapStore.getState().selection.status).toBe("none");
  });

  it("어림한 주소는 채우면서 확인해 달라고 한다", async () => {
    const { user } = setup(makeMatch("road_shape", { place: makePlace("road_shape", { within_m: 300 }) }));

    await pick(user);

    expect(lon()).toHaveValue("129.200000");
    expect(
      screen.getByText(
        "‘시험로 14-2’의 어림한 자리로 채웠습니다. 실제 건물은 대개 300m 안에 있으니 지도에서 확인해 주세요.",
      ),
    ).toBeInTheDocument();
    expect(nameCheckbox()).toBeChecked();
  });

  it.each(["town", "district", "withheld"] as const)("범위만 아는 %s 주소는 좌표를 채우지 않고 적어 둔 좌표도 비운다", async (basis) => {
    const { user } = setup(makeMatch(basis));
    await user.type(lon(), "129.1");
    await user.type(lat(), "35.7");
    await fillSize(user);

    await pick(user);

    expect(lon()).toHaveValue("");
    expect(lat()).toHaveValue("");
    expect(screen.getByLabelText("가로(동서, m)")).toHaveValue("300");
    expect(screen.getByLabelText("세로(남북, m)")).toHaveValue("200");
    expect(
      screen.getByText(/범위만 압니다\. 지도에서 자리를 확인해 좌표를 넣거나 구역을 직접 그려 주세요\./),
    ).toBeInTheDocument();
    expect(nameCheckbox()).not.toBeInTheDocument();
    // 지도는 그 범위로 옮긴다.
    expect(useMapStore.getState().boundsRequest?.bounds).toEqual([129.19, 35.79, 129.21, 35.81]);
  });

  it("점 주소로 채운 뒤 범위만 아는 주소를 고르면 좌표를 비워, 앞 자리에 구역이 생기지 않는다", async () => {
    const { user, onCreated } = setup();
    await pick(user);
    await fillSize(user);
    stubFetch({ [SEARCH]: () => jsonResponse(makeResponse({ matches: [makeMatch("town")] })) });
    await user.clear(address());
    await user.type(address(), "가상동{Enter}");
    await screen.findByText(/범위만 압니다/);

    expect(lon()).toHaveValue("");
    expect(lat()).toHaveValue("");
    await user.click(create());

    expect(zones()).toEqual([]);
    expect(onCreated).not.toHaveBeenCalled();
    expect(screen.getByText("중심 경도를 넣어 주세요.")).toBeInTheDocument();
    expect(screen.getByText("중심 위도를 넣어 주세요.")).toBeInTheDocument();
    expect(lon()).toHaveFocus();
  });

  it("주소 칸의 Enter는 찾기만 하고 구역을 만들지 않는다", async () => {
    const { user, onCreated } = setup();
    await user.type(lon(), "129.3");
    await user.type(lat(), "35.9");
    await fillSize(user);

    await pick(user);

    expect(zones()).toEqual([]);
    expect(onCreated).not.toHaveBeenCalled();
  });

  it("'구역 이름으로 쓰기'가 켜져 있으면 그 이름으로 만들고, 만든 뒤에는 문장을 지운다", async () => {
    const { user, onCreated } = setup();
    await pick(user);
    await fillSize(user);

    await user.click(create());

    expect(zones().map((zone) => zone.name)).toEqual(["시험로 14-2"]);
    expect(useZoneStore.getState().selectedId).toBe(zones()[0]!.id);
    expect(onCreated).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(FILLED, { exact: false })).not.toBeInTheDocument();
    expect(nameCheckbox()).not.toBeInTheDocument();
  });

  it("끄면 기본 이름을 붙인다", async () => {
    const { user } = setup();
    await pick(user);
    await fillSize(user);

    await user.click(nameCheckbox()!);
    await user.click(create());

    expect(zones().map((zone) => zone.name)).toEqual(["구역 1"]);
  });

  it("다음에 다시 고르면 '구역 이름으로 쓰기'는 다시 켜져 있다", async () => {
    const { user } = setup();
    await pick(user);
    await user.click(nameCheckbox()!);

    address().focus();
    await user.keyboard("{Enter}");

    await vi.waitFor(() => expect(nameCheckbox()).toBeChecked());
  });

  it("이름 규칙(50자)을 넘는 주소는 기본 이름을 붙인다", async () => {
    const { user } = setup(makeMatch("shops", { road_address: "가".repeat(51) }));
    await pick(user);
    await fillSize(user);

    await user.click(create());

    expect(zones().map((zone) => zone.name)).toEqual(["구역 1"]);
  });

  it.each(["중심 경도", "중심 위도"])("%s를 손으로 고치면 그 주소의 문장과 체크를 거둔다", async (label) => {
    const { user } = setup();
    await pick(user);
    await fillSize(user);

    await user.type(screen.getByLabelText(label), "1");

    expect(screen.queryByText(FILLED, { exact: false })).not.toBeInTheDocument();
    expect(nameCheckbox()).not.toBeInTheDocument();
    await user.click(create());
    expect(zones().map((zone) => zone.name)).toEqual(["구역 1"]);
  });

  it("크기만 고치면 문장은 남는다", async () => {
    const { user } = setup();
    await pick(user);

    await fillSize(user);

    expect(screen.getByText(FILLED, { exact: false })).toBeInTheDocument();
    expect(nameCheckbox()).toBeChecked();
  });

  it("'지도 중심 좌표로 채우기'도 문장을 거둔다", async () => {
    const { user } = setup();
    await pick(user);

    await user.click(screen.getByRole("button", { name: "지도 중심 좌표로 채우기" }));

    expect(lon()).toHaveValue("129.300000");
    expect(screen.queryByText(FILLED, { exact: false })).not.toBeInTheDocument();
  });

  it("지도에서 표시를 지워도 채운 좌표는 남는다", async () => {
    const { user } = setup();
    await pick(user);

    act(() => useAddressStore.getState().clear());

    expect(lon()).toHaveValue("129.200000");
    expect(screen.getByText(FILLED, { exact: false })).toBeInTheDocument();
  });

  it("언어를 바꾸면 문장과 체크 이름이 바뀌고 채운 값은 남는다", async () => {
    const { user, container } = setup();
    await pick(user);

    act(() => setLanguage("en"));

    expect(screen.getByText("Filled in with the position of ‘", { exact: false })).toHaveTextContent(
      "Filled in with the position of ‘시험로 14-2’.",
    );
    expect(screen.getByRole("checkbox", { name: "Use ‘시험로 14-2’ as the zone name" })).toBeChecked();
    expect(within(screen.getByRole("search")).getByRole("textbox", { name: "Find by address" })).toHaveValue(
      "시험로 14-2",
    );
    // 좌표 칸의 문구는 아직 옮기지 않았다. 주소 칸과 채운 문장·체크의 한글만 본다.
    const note = container.querySelector("form > p")!;
    const checkbox = container.querySelector("form > label")!;
    for (const part of [screen.getByRole("search"), note, checkbox]) expect(strayHangul(part)).toEqual([]);
  });

  it("영어의 어림·범위 문장", async () => {
    setLanguage("en");
    const { user } = setup(makeMatch("town"));

    await user.type(screen.getByRole("textbox", { name: "Find by address" }), "시험{Enter}");

    const sentence =
      "Only the extent of 가상동 is known for this address. Check the place on the map, then enter coordinates or draw the zone.";
    await vi.waitFor(() => expect(document.querySelector("form > p")).toHaveTextContent(sentence));
  });

  it("주소를 저장소와 콘솔에 남기지 않는다(구역 이름으로 쓴 것은 구역과 함께 저장된다)", async () => {
    const spies = (["log", "info", "warn", "error", "debug"] as const).map((level) =>
      vi.spyOn(console, level).mockImplementation(() => undefined),
    );
    const { user } = setup();

    await pick(user);

    expect(spies.flatMap((spy) => spy.mock.calls)).toEqual([]);
    expect(JSON.stringify({ ...window.localStorage })).not.toContain("시험로");
    await fillSize(user);
    await user.click(create());
    expect(JSON.stringify({ ...window.localStorage })).toContain("시험로 14-2");
  });
});

describe("그리기를 시작할 때", () => {
  it.each([
    ["그리기", { type: "draw", shape: "polygon" }],
    ["모양 고치기", { type: "edit", zoneId: "zone-1", deleting: false }],
  ] as const)("%s를 시작하면 찾는 중인 요청을 버려, 늦게 온 답이 좌표를 채우거나 지도를 옮기지 않는다", async (_, session) => {
    let answer: (response: Response) => void = () => undefined;
    const { user } = setup();
    const fetchMock = stubFetch({ [SEARCH]: () => new Promise<Response>((resolve) => (answer = resolve)) });
    await user.type(address(), "시험로 14-2{Enter}");

    act(() => useDrawStore.setState({ session }));
    await act(async () => answer(jsonResponse(makeResponse())));

    expect(fetchMock.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
    expect(useAddressStore.getState().choice).toBeNull();
    expect(useMapStore.getState().boundsRequest).toBeNull();
    expect(lon()).toHaveValue("");
    expect(address()).toHaveValue("시험로 14-2");
  });
});
