import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { formatDate } from "@/lib/format";
import { historyMessages } from "@/lib/histmap/messages.ko";
import { initialHistoryState, useHistoryStore } from "@/lib/histmap/store";
import { makeHistoryMap } from "@/lib/histmap/testing";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeMeta } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { HistoryControls } from "./history-controls";

const route = "/api/v1/history-map";
const group = () => screen.getByRole("group", { name: "과거 지도" });
const toggle = () => within(group()).getByRole("checkbox");
const slider = () => screen.queryByRole("slider", { name: "과거 지도 불투명도" });
const statusText = () => screen.queryAllByRole("status").map((node) => node.textContent).join("");

beforeEach(() => {
  useHistoryStore.setState(initialHistoryState);
  useMapStore.setState(initialMapState);
});

/** 지도 정보를 이미 받은 상태. 다시 받지 않는다. */
function renderReady(map = makeHistoryMap()) {
  useHistoryStore.setState({ load: { status: "ready", map } });
  return render(<HistoryControls />);
}

describe("과거 지도 묶음", () => {
  it("만들지 않았으면 아무것도 두지 않는다", async () => {
    const fetchMock = stubFetch({ [route]: () => jsonResponse({ available: false, map: null }) });
    const { container } = render(<HistoryControls />);
    await act(async () => undefined);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(useHistoryStore.getState().load).toEqual({ status: "absent" });
    expect(container).toBeEmptyDOMElement();
  });

  it("받는 동안에도 자리를 차지하지 않는다", () => {
    stubFetch({ [route]: () => new Promise<Response>(() => undefined) });
    const { container } = render(<HistoryControls />);
    expect(container).toBeEmptyDOMElement();
  });

  it("받지 못하면 묶음 안에 서버의 문장으로 알리고 다시 시도한다", async () => {
    const user = userEvent.setup();
    const fetchMock = stubFetch({
      [route]: () =>
        jsonResponse({ error: { code: "data_not_ready", message: "과거 지도 파일을 사용할 수 없습니다.", details: null } }, { status: 503 }),
    });
    render(<HistoryControls />);

    expect(await screen.findByText("과거 지도 파일을 사용할 수 없습니다.")).toBeInTheDocument();
    expect(within(group()).getByText(historyMessages.loadFailed)).toBeInTheDocument();

    fetchMock.mockImplementation(async () => jsonResponse({ available: true, map: makeHistoryMap() }));
    await user.click(screen.getByRole("button", { name: "과거 지도 다시 시도" }));

    expect(toggle()).not.toBeChecked();
    expect(screen.queryByText(historyMessages.loadFailed)).not.toBeInTheDocument();
  });

  it("이름, 위치 차이, 덮는 범위는 응답의 값으로 적는다. 처음에는 꺼져 있다", () => {
    renderReady();
    expect(screen.getByRole("checkbox", { name: "1901–1903년에 고친 1:25,000 시험 지형도" })).not.toBeChecked();
    expect(group()).toHaveTextContent("위치 차이는 보통 45m(최대 1.2km)이며, 분석한 땅의 55.5%를 덮습니다.");
    expect(slider()).not.toBeInTheDocument();
  });

  it("고친 해가 하나면 그 해만 적는다", () => {
    const map = makeHistoryMap();
    renderReady({ ...map, sheets: map.sheets.slice(0, 1) });
    expect(screen.getByRole("checkbox", { name: "1903년에 고친 1:25,000 시험 지형도" })).toBeInTheDocument();
  });

  it("켜면 불투명도 조절이 생긴다. 처음 70%이고 5% 단위다", async () => {
    const user = userEvent.setup();
    renderReady();

    await user.click(toggle());

    expect(useHistoryStore.getState().shown).toBe(true);
    expect(slider()).toHaveValue("70");
    expect(slider()).toHaveAttribute("step", "5");
    expect(slider()).toHaveAttribute("aria-valuetext", "70%");
    fireEvent.change(slider()!, { target: { value: "35" } });
    expect(useHistoryStore.getState().opacity).toBeCloseTo(0.35);
    expect(within(group()).getByText("35%")).toBeInTheDocument();

    await user.click(toggle());
    expect(slider()).not.toBeInTheDocument();
  });

  it("자세한 설명은 접혀 있고, 펴면 도엽, 설명, 출처를 응답 그대로 보인다", async () => {
    const user = userEvent.setup();
    const map = makeHistoryMap();
    renderReady(map);
    const button = screen.getByRole("button", { name: "자세한 설명" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("시험용 설명 하나.")).not.toBeVisible();

    await user.click(button);

    expect(screen.getByText(map.title)).toBeVisible();
    for (const note of map.notes) expect(screen.getByText(note)).toBeVisible();
    expect(screen.getByText("시험갑(試驗甲)").closest("li")).toHaveTextContent("1900년 측도, 1903년 수정");
    const link = screen.getByRole("link", { name: "시험갑 원본 보기" });
    expect(link).toHaveAttribute("href", "https://purl.example.test/a");
    expect(link).toHaveAttribute("target", "_blank");
    expect(screen.getByRole("link", { name: "시험을 원본 보기" })).toHaveAttribute("href", "https://purl.example.test/b");
    expect(screen.getByText("시험 도서관 <원자료>")).toBeVisible();
    expect(screen.getByText("시험용 이용 조건")).toBeVisible();
    expect(screen.getByText(formatDate(map.retrieved_at))).toBeVisible();
  });

  it("분석 결과를 칠하고 있을 때 켜면 가려진다고 알린다", () => {
    useMapStore.setState({ metaState: { status: "ready", meta: makeMeta() } });
    renderReady();
    const warning = () => screen.queryByText(historyMessages.hidesResults);
    expect(warning()).not.toBeInTheDocument();

    act(() => useHistoryStore.getState().setShown(true));
    expect(warning()).toHaveTextContent("분석 결과의 불투명도를 낮추거나 '표시 안 함'을 고르면");

    act(() => useMapStore.getState().setViewKind("none"));
    expect(warning()).not.toBeInTheDocument();

    act(() => useMapStore.setState({ viewKind: "risk", metaState: { status: "error", kind: "not_ready", message: "없음" } }));
    expect(warning()).not.toBeInTheDocument();
  });

  it("타일을 받지 못하면 한 줄로 알리고 다시 받게 한다", async () => {
    const user = userEvent.setup();
    renderReady();
    act(() => useHistoryStore.getState().setShown(true));
    expect(statusText()).toBe("");

    act(() => useHistoryStore.getState().setTileFailed(true));
    expect(statusText()).toContain(historyMessages.tileError);

    await user.click(screen.getByRole("button", { name: "과거 지도 다시 받기" }));
    expect(useHistoryStore.getState()).toMatchObject({ tileFailed: false, tileRetry: 1 });
    expect(statusText()).toBe("");
  });

  it("그려지지 않는 먼 축척이면 알린다", () => {
    renderReady();
    act(() => useHistoryStore.getState().setShown(true));
    const at = (zoom: number) => act(() => useMapStore.setState({ viewport: { lng: 129.2, lat: 35.85, zoom } }));

    at(8.4);
    expect(screen.getByText(historyMessages.tooFar)).toBeInTheDocument();
    at(8.5);
    expect(screen.queryByText(historyMessages.tooFar)).not.toBeInTheDocument();
  });
});
