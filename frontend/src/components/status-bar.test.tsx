import { Profiler } from "react";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  CoordinateReadout,
  ScaleReadout,
  ServerStatusReadout,
  StatusBar,
} from "@/components/status-bar";
import { setLanguage } from "@/lib/i18n/language";
import { messages } from "@/lib/messages";
import { initialMapState, useMapStore } from "@/lib/store";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { makeMeta } from "@/test-utils/api-fixtures";

const HEALTH = "/api/v1/health";

function health(dataReady: boolean): Response {
  return jsonResponse({ status: "ok", app: "chigis", version: "0.1.0", data_ready: dataReady });
}

beforeEach(() => {
  useMapStore.setState(initialMapState);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("좌표 표시", () => {
  it("지도가 만들어지기 전에는 값을 비워 보인다", () => {
    render(<CoordinateReadout />);

    expect(screen.getByText(messages.status.centerLabel)).toBeInTheDocument();
    expect(screen.getAllByText(/—/)).toHaveLength(2);
  });

  it("마우스가 지도 밖이면 지도 중심 좌표를 '중심'으로 소수점 5자리까지 보인다", () => {
    useMapStore.setState({ viewport: { lng: 129.22467, lat: 35.85621, zoom: 10 } });

    render(<CoordinateReadout />);

    expect(screen.getByText("중심")).toBeInTheDocument();
    expect(screen.getByText("경도 129.22467")).toBeInTheDocument();
    expect(screen.getByText("위도 35.85621")).toBeInTheDocument();
  });

  it("마우스가 지도 위에 있으면 마우스 좌표를 '커서'로 보인다", () => {
    useMapStore.setState({
      viewport: { lng: 129.2, lat: 35.8, zoom: 10 },
      pointer: { lng: 129.123456789, lat: 35.987654321 },
    });

    render(<CoordinateReadout />);

    expect(screen.getByText("커서")).toBeInTheDocument();
    expect(screen.queryByText("중심")).not.toBeInTheDocument();
    expect(screen.getByText("경도 129.12346")).toBeInTheDocument();
    expect(screen.getByText("위도 35.98765")).toBeInTheDocument();
  });

  it("마우스가 지도를 벗어나면 다시 중심 좌표로 돌아간다", () => {
    useMapStore.setState({
      viewport: { lng: 129.2, lat: 35.8, zoom: 10 },
      pointer: { lng: 129.1, lat: 35.9 },
    });
    render(<CoordinateReadout />);

    act(() => useMapStore.getState().setPointer(null));

    expect(screen.getByText("중심")).toBeInTheDocument();
    expect(screen.getByText("경도 129.20000")).toBeInTheDocument();
  });
});

describe("축척 표시", () => {
  it("지도 중심의 위도와 줌으로 1:N을 계산해 보인다", () => {
    useMapStore.setState({ viewport: { lng: 129.2247, lat: 35.8562, zoom: 10 } });

    render(<ScaleReadout />);

    expect(screen.getByText("축척")).toBeInTheDocument();
    expect(screen.getByText("1:221,000")).toBeInTheDocument();
  });

  it("지도가 만들어지기 전에는 값을 비워 보인다", () => {
    render(<ScaleReadout />);

    expect(screen.getByText("—")).toBeInTheDocument();
  });

  it("줌이 바뀌면 축척도 바뀐다", () => {
    useMapStore.setState({ viewport: { lng: 129.2247, lat: 35.8562, zoom: 10 } });
    render(<ScaleReadout />);

    act(() => useMapStore.getState().setViewport({ lng: 129.2247, lat: 35.8562, zoom: 12 }));

    expect(screen.getByText("1:55,300")).toBeInTheDocument();
  });
});

describe("다시 그리기 범위", () => {
  it("마우스가 움직여도 축척 조각은 다시 그리지 않는다", () => {
    useMapStore.setState({ viewport: { lng: 129.2, lat: 35.8, zoom: 10 } });
    const onScaleRender = vi.fn();
    const onCoordinateRender = vi.fn();
    render(
      <>
        <Profiler id="coordinate" onRender={onCoordinateRender}>
          <CoordinateReadout />
        </Profiler>
        <Profiler id="scale" onRender={onScaleRender}>
          <ScaleReadout />
        </Profiler>
      </>,
    );
    onScaleRender.mockClear();
    onCoordinateRender.mockClear();

    act(() => useMapStore.getState().setPointer({ lng: 129.1, lat: 35.9 }));
    act(() => useMapStore.getState().setPointer({ lng: 129.11, lat: 35.91 }));

    expect(onCoordinateRender).toHaveBeenCalledTimes(2);
    expect(onScaleRender).not.toHaveBeenCalled();
  });
});

describe("서버 상태", () => {
  it("확인하는 동안에는 '서버 확인 중'을 보인다", async () => {
    stubFetch({ [HEALTH]: () => new Promise<Response>(() => undefined) });

    render(<ServerStatusReadout />);

    expect(screen.getByRole("status")).toHaveTextContent("서버 확인 중");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it.each([
    ["ko", "서버가 켜지는 중일 수 있음(1분쯤)"],
    ["en", "Server may be starting (about 1 min)"],
  ] as const)("답이 5초 넘게 없으면 켜지는 중일 수 있다고 알리고(%s) 다시 확인 버튼은 두지 않는다", async (language, text) => {
    setLanguage(language);
    vi.useFakeTimers();
    stubFetch({ [HEALTH]: () => new Promise<Response>(() => undefined) });

    render(<ServerStatusReadout />);
    await act(() => vi.advanceTimersByTimeAsync(5000));

    expect(screen.getByRole("status")).toHaveTextContent(text);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    // 연결 안 됨처럼 경고 색을 쓰지 않는다.
    expect(screen.getByText(text)).not.toHaveClass("text-warn-ink");
  });

  it("서버가 응답하고 분석 데이터가 있으면 '분석 데이터 준비됨'을 보인다", async () => {
    stubFetch({ [HEALTH]: () => health(true) });

    render(<ServerStatusReadout />);

    expect(await screen.findByText("분석 데이터 준비됨")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("서버가 응답했지만 분석 데이터가 없으면 '분석 데이터 없음'을 보인다", async () => {
    stubFetch({ [HEALTH]: () => health(false) });

    render(<ServerStatusReadout />);

    expect(await screen.findByText("분석 데이터 없음")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("서버에 연결할 수 없으면 '서버 연결 안 됨'과 다시 확인 버튼을 보인다", async () => {
    stubFetch({});

    render(<ServerStatusReadout />);

    expect(await screen.findByText("서버 연결 안 됨")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 확인" })).toBeInTheDocument();
  });

  it("HTTP 오류도 연결 안 됨으로 본다", async () => {
    stubFetch({ [HEALTH]: () => new Response("오류", { status: 500 }) });

    render(<ServerStatusReadout />);

    expect(await screen.findByText("서버 연결 안 됨")).toBeInTheDocument();
  });

  it("다시 확인을 누르면 다시 조회해 결과를 바꾼다", async () => {
    const user = userEvent.setup();
    const fetchMock = stubFetch({});
    render(<ServerStatusReadout />);
    await screen.findByText("서버 연결 안 됨");

    fetchMock.mockImplementation(async () => health(false));
    await user.click(screen.getByRole("button", { name: "다시 확인" }));

    expect(await screen.findByText("분석 데이터 없음")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("다시 확인하는 동안에는 확인 중으로 바뀌고 버튼이 사라진다", async () => {
    const user = userEvent.setup();
    const fetchMock = stubFetch({});
    render(<ServerStatusReadout />);
    await screen.findByText("서버 연결 안 됨");

    fetchMock.mockImplementation(() => new Promise<Response>(() => undefined));
    await user.click(screen.getByRole("button", { name: "다시 확인" }));

    expect(screen.getByText("서버 확인 중")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("화면을 떠나면 진행 중인 조회를 중단한다", () => {
    let signal: AbortSignal | undefined;
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      signal = init?.signal ?? undefined;
      return new Promise<Response>(() => undefined);
    });
    vi.stubGlobal("fetch", fetchMock);

    const { unmount } = render(<ServerStatusReadout />);
    expect(signal?.aborted).toBe(false);

    unmount();

    expect(signal?.aborted).toBe(true);
  });
});

describe("상태 표시줄", () => {
  it("좌표계를 표시용과 분석용으로 나누어 적는다", async () => {
    stubFetch({ [HEALTH]: () => health(true) });

    render(<StatusBar />);

    const bar = screen.getByRole("contentinfo", { name: "상태 표시줄" });
    expect(within(bar).getByText("표시 EPSG:3857 · 분석 EPSG:5179")).toBeInTheDocument();
    await waitFor(() => expect(within(bar).getByText("분석 데이터 준비됨")).toBeInTheDocument());
  });

  it("마우스 좌표처럼 자주 바뀌는 값은 알림 영역(live region)이 아니다", async () => {
    stubFetch({ [HEALTH]: () => health(true) });

    render(<StatusBar />);
    await screen.findByText("분석 데이터 준비됨");

    const statuses = screen.getAllByRole("status");
    expect(statuses).toHaveLength(1);
    expect(statuses[0]).toHaveTextContent("분석 데이터 준비됨");
  });
});

describe("분석 상태", () => {
  const bar = () => screen.getByRole("contentinfo", { name: "상태 표시줄" });

  it("분석 ID와 만든 날짜, 자료 상태를 적는다", () => {
    stubFetch({ [HEALTH]: () => health(true) });
    useMapStore.setState({ metaState: { status: "ready", meta: makeMeta() } });

    render(<StatusBar />);

    expect(within(bar()).getByText("R1-0000000000 · 2026. 12. 20.", { exact: false })).toBeInTheDocument();
    expect(within(bar()).getByText("시뮬레이션 데이터")).toBeInTheDocument();
  });

  it.each([
    ["risk", "tomb", "종합 위험도 87 높음"],
    ["type", "buddhist", "불교유산 위험도 87 높음"],
    ["environment", "tomb", "환경 유사도 87 높음"],
    ["confidence", "tomb", "데이터 신뢰도 87 매우 높음"],
    ["uncertainty", "tomb", "예측 불확실성 87 매우 높음"],
  ] as const)("마우스 아래 격자의 %s 값을 등급과 함께 보인다", (viewKind, heritageType, text) => {
    stubFetch({ [HEALTH]: () => health(true) });
    useMapStore.setState({
      metaState: { status: "ready", meta: makeMeta() },
      viewKind,
      heritageType,
      hover: { cellId: "100m_E1_N2", value: 87 },
    });

    render(<StatusBar />);

    expect(within(bar()).getByText(text)).toBeInTheDocument();
  });

  it("마우스가 격자 밖이거나 표시 안 함이면 값을 적지 않는다", () => {
    stubFetch({ [HEALTH]: () => health(true) });
    useMapStore.setState({
      metaState: { status: "ready", meta: makeMeta() },
      viewKind: "none",
      hover: { cellId: "100m_E1_N2", value: 87 },
    });

    render(<StatusBar />);

    expect(within(bar()).queryByText(/87/)).not.toBeInTheDocument();
  });
});
