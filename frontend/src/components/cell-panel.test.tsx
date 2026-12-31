import "@/test-utils/trailing-slash";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CellPanel } from "@/components/cell-panel";
import type { CellDetail } from "@/lib/api";
import { initialEvidenceOpenState, useEvidenceOpenStore } from "@/lib/cell-evidence/open-state";
import type { FeatureStatus } from "@/lib/api/features";
import { resetFeatures } from "@/lib/features/use-feature";
import { setLanguage } from "@/lib/i18n/language";
import { loadMeta } from "@/lib/meta-loader";
import { retrySelection } from "@/lib/selection";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeCell, makeMeta } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

vi.mock("@/lib/selection", () => ({ retrySelection: vi.fn(), clearSelection: vi.fn(), selectCell: vi.fn() }));
vi.mock("@/lib/meta-loader", () => ({ loadMeta: vi.fn() }));

beforeEach(() => {
  useMapStore.setState(initialMapState);
  useEvidenceOpenStore.setState(initialEvidenceOpenState);
  vi.mocked(loadMeta).mockClear();
  resetFeatures();
});

const serveFeatures = (graph: FeatureStatus) =>
  stubFetch({
    "/api/v1/features": () => jsonResponse({ georef: "missing", graph, oldmap: "missing", embedding: "missing" }),
  });

const POINT = { lon: 129.3, lat: 35.9 };

function renderCell(cell: CellDetail = makeCell()) {
  useMapStore.setState({
    metaState: { status: "ready", meta: makeMeta() },
    selection: { status: "ready", target: POINT, cell },
  });
  const onClose = vi.fn();
  const onClear = vi.fn();
  render(<CellPanel open explicit onClose={onClose} onClear={onClear} />);
  return { onClose, onClear, panel: screen.getByRole("complementary", { name: "선택한 격자" }) };
}

const block = (name: string) => screen.getByRole("group", { name });

describe("선택한 격자 요약", () => {
  it("격자 ID와 좌표, 자료 상태, 계산 단위 안내를 보인다", () => {
    const { panel } = renderCell();
    expect(within(panel).getByText("100m_E1000000_N1700000")).toBeInTheDocument();
    expect(within(panel).getByText("위도 35.90000 · 경도 129.30000")).toBeInTheDocument();
    expect(within(panel).getByText("시뮬레이션 데이터")).toBeInTheDocument();
    expect(within(panel).getByText("격자 100m는 계산 단위이며 위치 정확도가 아닙니다.")).toBeInTheDocument();
  });

  it("세 지표를 서로 다른 묶음에 숫자, 등급, 뜻과 함께 보이고 합치지 않는다", () => {
    renderCell();
    expect(block("종합 위험도")).toHaveTextContent("87.2");
    expect(block("종합 위험도")).toHaveTextContent("높음");
    expect(block("종합 위험도")).toHaveTextContent("발견 확률이 아닙니다");
    expect(block("종합 위험도")).toHaveTextContent("환경 유사도만 보면 71.3 보통");
    expect(block("데이터 신뢰도")).toHaveTextContent("66.4");
    expect(block("데이터 신뢰도")).not.toHaveTextContent("87.2");
    expect(block("예측 불확실성")).toHaveTextContent("12.3");
    expect(block("예측 불확실성")).toHaveTextContent("보통");
  });

  it("가장 높은 유형을 보이고 표본이 적으면 알린다", () => {
    const cell = makeCell();
    renderCell(makeCell({ risk: { ...cell.risk, dominant_type: "fortress" } }));
    const type = block("가장 높은 유형");
    expect(type).toHaveTextContent("성곽·관아");
    expect(type).toHaveTextContent("50.0");
    expect(type).toHaveTextContent("표본이 적어 거리만으로 계산했습니다.");
  });

  it("지정·보호구역과 겹치면 점수보다 먼저 이름·종목·구분을 알린다", () => {
    const { panel } = renderCell();
    const notice = within(panel).getByText("지정·보호구역과 겹칩니다").closest("[role='note']") as HTMLElement;
    expect(notice).toHaveTextContent("시험용 유산 1 (사적) · 지정구역");
    expect(panel.textContent!.indexOf("지정·보호구역과 겹칩니다")).toBeLessThan(panel.textContent!.indexOf("87.2"));
    expect(within(panel).queryByText("가장 가까운 유산")).not.toBeInTheDocument();
  });

  it("겹치지 않으면 가장 가까운 유산과 거리를 보인다", () => {
    const cell = makeCell();
    const nearest = { ...cell.heritage.nearest!, distance_m: 1234 };
    renderCell(makeCell({ heritage: { overlaps: [], nearest } }));
    expect(screen.queryByText("지정·보호구역과 겹칩니다")).not.toBeInTheDocument();
    expect(block("가장 가까운 유산")).toHaveTextContent("시험용 유산 1 (사적)");
    expect(block("가장 가까운 유산")).toHaveTextContent("1.2km");
  });

  it("유산 자료가 없으면 그렇다고 적는다", () => {
    renderCell(makeCell({ heritage: { overlaps: [], nearest: null } }));
    expect(block("가장 가까운 유산")).toHaveTextContent("지정·보호구역 자료가 없습니다.");
  });

  it("주의가 있으면 세 지표 바로 아래에 문장과 환경 유사도를 함께 보인다", () => {
    const message = "알려진 유산에서 먼 곳입니다. 환경 유사도를 함께 보세요.";
    const { panel } = renderCell(makeCell({ warnings: [{ code: "far_from_known_sites", message }] }));
    const notice = within(panel).getByText(message).closest("[role='note']") as HTMLElement;
    expect(notice).toHaveTextContent("환경 유사도 71.3 보통");
    const text = panel.textContent!;
    expect(text.indexOf("12.3")).toBeLessThan(text.indexOf(message));
    expect(text.indexOf(message)).toBeLessThan(text.indexOf("가장 높은 유형"));
  });

  it("선택 해제와 닫기를 부른다", async () => {
    const user = userEvent.setup();
    const { onClose, onClear } = renderCell();
    await user.click(screen.getByRole("button", { name: "선택 해제" }));
    await user.click(screen.getByRole("button", { name: "닫기" }));
    expect(onClear).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

describe("근거 부족 표시", () => {
  const far = [{ code: "far_from_known_sites", message: "알려진 유산에서 먼 곳입니다." }];

  it("알려진 유산에서 먼 격자는 종합 위험도의 등급 옆에 '근거 부족'을 보이고, 점수와 등급은 그대로다", () => {
    renderCell(makeCell({ warnings: far }));

    expect(within(block("종합 위험도")).getByText("근거 부족")).toBeInTheDocument();
    expect(block("종합 위험도")).toHaveTextContent("87.2 높음 근거 부족");
    expect(block("데이터 신뢰도")).not.toHaveTextContent("근거 부족");
    expect(block("예측 불확실성")).not.toHaveTextContent("근거 부족");
  });

  it.each([
    ["경고가 없는 격자", []],
    ["다른 경고만 있는 격자", [{ code: "other", message: "다른 주의" }]],
  ] as const)("%s에는 보이지 않는다", (_name, warnings) => {
    renderCell(makeCell({ warnings }));

    expect(screen.queryByText("근거 부족")).not.toBeInTheDocument();
  });

  it("영어 화면에서는 'Limited evidence'다", () => {
    setLanguage("en");
    useMapStore.setState({
      metaState: { status: "ready", meta: makeMeta() },
      selection: { status: "ready", target: POINT, cell: makeCell({ warnings: far }) },
    });
    render(<CellPanel open explicit onClose={() => undefined} onClear={() => undefined} />);

    expect(screen.getByText("Limited evidence")).toBeInTheDocument();
  });
});

describe("선택한 격자의 상태", () => {
  const render_ = () => render(<CellPanel open explicit onClose={() => undefined} onClear={() => undefined} />);

  it("불러오는 중을 알린다", () => {
    useMapStore.setState({ selection: { status: "loading", target: POINT } });
    render_();
    expect(screen.getByText("격자 정보를 불러오는 중입니다.")).toBeInTheDocument();
  });

  it("수면이나 경계 밖은 서버의 안내를 그대로 보이고 다시 시도는 없다", () => {
    useMapStore.setState({ selection: { status: "notice", target: POINT, message: "수면이라 분석하지 않은 위치입니다." } });
    render_();
    expect(screen.getByRole("note")).toHaveTextContent("수면이라 분석하지 않은 위치입니다.");
    expect(screen.queryByRole("button", { name: "다시 시도" })).not.toBeInTheDocument();
  });

  it("통신 오류는 다시 시도할 수 있다", async () => {
    const user = userEvent.setup();
    useMapStore.setState({ selection: { status: "error", target: POINT, message: "서버에 연결하지 못했습니다." } });
    render_();
    await user.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(retrySelection).toHaveBeenCalledTimes(1);
  });

  it("고른 것이 없으면 내용이 없다", () => {
    render_();
    expect(screen.queryByText("선택 해제")).not.toBeInTheDocument();
    act(() => useMapStore.setState({ selection: { status: "loading", target: POINT } }));
    expect(screen.getByText("격자 정보를 불러오는 중입니다.")).toBeInTheDocument();
  });
});

describe("점수의 근거", () => {
  it("요약 바로 아래에 '점수의 근거'를 둔다", () => {
    const { panel } = renderCell();

    expect(within(panel).getByRole("heading", { level: 3, name: "점수의 근거" })).toBeInTheDocument();
    const shown = panel.textContent!;
    expect(shown.indexOf("격자 100m는 계산 단위")).toBeLessThan(shown.indexOf("점수의 근거"));
  });

  it("패널의 제목 단계가 건너뛰지 않는다(h2 → h3 → h4 → h5)", async () => {
    const user = userEvent.setup();
    const { panel } = renderCell();
    for (const name of [/^신뢰도에서/, /^지형 값/, /^계산에 쓰지 못한 자료/, /^한계와 출처/]) {
      await user.click(within(panel).getByRole("button", { name }));
    }

    const levels = within(panel).getAllByRole("heading").map((node) => Number(node.tagName.slice(1)));
    expect(levels[0]).toBe(2);
    levels.reduce((previous, level) => {
      expect(level).toBeLessThanOrEqual(previous + 1);
      return level;
    });
    expect(Math.max(...levels)).toBe(5);
  });

  it("요약에 있는 것(겹치는 유산, 주의 문장, 세 지표)은 되풀이하지 않는다", () => {
    const message = "알려진 유산에서 먼 곳입니다. 환경 유사도를 함께 보세요.";
    const { panel } = renderCell(makeCell({ warnings: [{ code: "far_from_known_sites", message }] }));

    expect(within(panel).getAllByText("지정·보호구역과 겹칩니다")).toHaveLength(1);
    expect(within(panel).getAllByText(message)).toHaveLength(1);
    expect(panel.textContent!.split("시험용 유산 1")).toHaveLength(2);
    for (const name of ["종합 위험도", "데이터 신뢰도", "예측 불확실성"]) {
      expect(within(panel).getAllByRole("group", { name })).toHaveLength(1);
    }
    expect(panel.textContent!.split("예측 불확실성")).toHaveLength(2);
  });

  it("다른 격자를 골라도 펼친 항목이 남는다", async () => {
    const user = userEvent.setup();
    renderCell();
    await user.click(screen.getByRole("button", { name: /^지형 값/ }));

    act(() => useMapStore.setState({ selection: { status: "loading", target: POINT } }));
    act(() =>
      useMapStore.setState({
        selection: { status: "ready", target: POINT, cell: makeCell({ cell_id: "100m_E1100000_N1700000" }) },
      }),
    );

    expect(screen.getByRole("button", { name: /^지형 값/ })).toHaveAttribute("aria-expanded", "true");
  });

  it("분석 정보를 받는 중이면 요약은 두고 근거 대신 그렇다고 적는다", () => {
    useMapStore.setState({
      metaState: { status: "loading" },
      selection: { status: "ready", target: POINT, cell: makeCell() },
    });
    render(<CellPanel open explicit onClose={() => undefined} onClear={() => undefined} />);

    expect(screen.getByText("점수의 근거를 불러오는 중입니다.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "점수의 근거" })).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: "종합 위험도" })).toBeInTheDocument();
  });

  it("분석 정보를 받지 못했으면 이유를 알리고 다시 받을 수 있다", async () => {
    const user = userEvent.setup();
    useMapStore.setState({
      metaState: { status: "error", kind: "network", message: "분석 정보를 불러오지 못했습니다." },
      selection: { status: "ready", target: POINT, cell: makeCell() },
    });
    render(<CellPanel open explicit onClose={() => undefined} onClear={() => undefined} />);

    const notice = screen.getByText("점수의 근거를 보일 수 없습니다.").closest("[role='note']") as HTMLElement;
    expect(notice).toHaveTextContent("분석 정보를 불러오지 못했습니다.");
    await user.click(within(notice).getByRole("button", { name: "분석 정보 다시 시도" }));
    expect(loadMeta).toHaveBeenCalledTimes(1);
  });

  it("분석 결과가 아직 없다는 답에는 다시 시도를 두지 않는다", () => {
    useMapStore.setState({
      metaState: { status: "error", kind: "not_ready", message: "분석 결과가 아직 없습니다." },
      selection: { status: "ready", target: POINT, cell: makeCell() },
    });
    render(<CellPanel open explicit onClose={() => undefined} onClear={() => undefined} />);

    expect(screen.getByText("분석 결과가 아직 없습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /다시 시도/ })).not.toBeInTheDocument();
  });
});

describe("격자 ID 복사", () => {
  const copyButton = () => screen.getByRole("button", { name: "격자 ID 복사" });

  it("보이는 격자 ID를 복사하고 알린다", async () => {
    // userEvent.setup()이 시험용 클립보드를 붙인다.
    const user = userEvent.setup();
    renderCell();

    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    await user.click(copyButton());

    expect(await navigator.clipboard.readText()).toBe("100m_E1000000_N1700000");
    expect(screen.getByRole("status")).toHaveTextContent("격자 ID를 복사했습니다.");
  });

  it("복사에 실패하면 알린다", async () => {
    const user = userEvent.setup();
    const write = vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("denied"));
    renderCell();

    await user.click(copyButton());

    expect(screen.getByRole("status")).toHaveTextContent("격자 ID를 복사하지 못했습니다.");
    write.mockRestore();
  });

  it("클립보드를 쓸 수 없는 곳(https가 아닌 주소)에서도 실패를 알린다", async () => {
    const user = userEvent.setup();
    const original = Object.getOwnPropertyDescriptor(navigator, "clipboard")!;
    Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true });
    renderCell();

    await user.click(copyButton());

    expect(screen.getByRole("status")).toHaveTextContent("격자 ID를 복사하지 못했습니다.");
    Object.defineProperty(navigator, "clipboard", original);
  });

  it("다른 격자를 고르면 앞 격자의 알림은 남지 않는다", async () => {
    const user = userEvent.setup();
    renderCell();
    await user.click(copyButton());

    act(() =>
      useMapStore.setState({
        selection: { status: "ready", target: POINT, cell: makeCell({ cell_id: "100m_E1100000_N1700000" }) },
      }),
    );

    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });
});

describe("선택 해제의 자리", () => {
  const clearButtons = () => screen.getAllByRole("button", { name: "선택 해제" });
  const copyButton = () => screen.getByRole("button", { name: "격자 ID 복사" });
  const follows = (first: Element, second: Element) =>
    Boolean(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING);

  it("격자를 골랐으면 격자 ID 아래에 '격자 ID 복사'와 한 줄로 두고, 하나뿐이다", () => {
    const { panel } = renderCell();

    expect(clearButtons()).toHaveLength(1);
    expect(copyButton().nextElementSibling).toBe(clearButtons()[0]);
    const shown = panel.textContent!;
    expect(shown.indexOf("100m_E1000000_N1700000")).toBeLessThan(shown.indexOf("격자 ID 복사"));
    expect(shown.indexOf("선택 해제")).toBeLessThan(shown.indexOf("중심 좌표"));
  });

  it("복사 결과 알림은 두 버튼 아래에 나온다", async () => {
    const user = userEvent.setup();
    renderCell();
    await user.click(copyButton());

    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("격자 ID를 복사했습니다.");
    expect(follows(clearButtons()[0]!, status)).toBe(true);
    expect(clearButtons()[0]!.parentElement).not.toContainElement(status);
  });

  it("키보드 순서가 화면 순서와 같다(복사 → 선택 해제 → 근거)", async () => {
    const user = userEvent.setup();
    renderCell();
    copyButton().focus();

    await user.tab();
    expect(clearButtons()[0]).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: /^유형별 결과와 근거/ })).toHaveFocus();
  });

  it("키보드로 눌러도 눌린 사건을 그대로 넘긴다(앱이 이 값을 보고 초점을 지도에 돌려준다)", async () => {
    const user = userEvent.setup();
    const { onClear } = renderCell();
    clearButtons()[0]!.focus();

    await user.keyboard("{Enter}");

    expect(onClear).toHaveBeenCalledTimes(1);
    expect(onClear.mock.calls[0]?.[0]).toHaveProperty("detail", 0);
  });

  it.each([
    ["읽는 중", { status: "loading", target: POINT }, "격자 정보를 불러오는 중입니다."],
    ["안내", { status: "notice", target: POINT, message: "수면이라 분석하지 않은 위치입니다." }, "수면이라 분석하지 않은 위치입니다."],
    ["오류", { status: "error", target: POINT, message: "서버에 연결하지 못했습니다." }, "서버에 연결하지 못했습니다."],
  ] as const)("%s 상태에서는 지금처럼 내용 뒤에 하나만 둔다", (_, selection, content) => {
    useMapStore.setState({ selection });
    render(<CellPanel open explicit onClose={() => undefined} onClear={() => undefined} />);

    expect(clearButtons()).toHaveLength(1);
    expect(follows(screen.getByText(content), clearButtons()[0]!)).toBe(true);
  });
});

describe("선택한 격자: 관계 화면으로 가는 링크", () => {
  const links = () => screen.queryAllByRole("link", { name: /관계 찾아보기$/ });

  it("겹치는 유산마다 한 번씩 그 유산의 관계 화면을 여는 링크를 둔다", async () => {
    serveFeatures("available");
    const cell = makeCell();
    const first = cell.heritage.overlaps[0]!;
    renderCell(
      makeCell({
        heritage: {
          ...cell.heritage,
          overlaps: [first, { ...first, zone: "protection" }, { ...first, code: "00000000000000002", name: "시험용 유산 2" }],
        },
      }),
    );

    await screen.findByRole("link", { name: "시험용 유산 1 관계 찾아보기" });
    expect(links().map((link) => [link.textContent, link.getAttribute("href"), link.getAttribute("target")])).toEqual([
      ["시험용 유산 1 관계 찾아보기", "/graph/#id=00000000000000001", null],
      ["시험용 유산 2 관계 찾아보기", "/graph/#id=00000000000000002", null],
    ]);
  });

  it("겹치지 않으면 가장 가까운 유산에 둔다", async () => {
    serveFeatures("broken");
    const cell = makeCell();
    const nearest = { ...cell.heritage.overlaps[0]!, name: "시험용 가까운 유산", distance_m: 30 };
    renderCell(makeCell({ heritage: { overlaps: [], nearest } }));

    const link = await screen.findByRole("link", { name: "시험용 가까운 유산 관계 찾아보기" });
    expect(block("가장 가까운 유산")).toContainElement(link);
    expect(link).toHaveAttribute("href", "/graph/#id=00000000000000001");
  });

  it("관계 자료가 없으면 링크를 두지 않는다", async () => {
    const fetchMock = serveFeatures("missing");
    renderCell();

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await act(async () => undefined);
    expect(links()).toEqual([]);
  });
});
