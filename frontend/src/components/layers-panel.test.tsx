import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LayersPanel } from "@/components/layers-panel";
import { mapColor } from "@/components/ui/fill";
import { initialHistoryState, useHistoryStore } from "@/lib/histmap/store";
import { makeHistoryMap } from "@/lib/histmap/testing";
import { loadMeta } from "@/lib/meta-loader";
import { messages } from "@/lib/messages";
import { PALETTES } from "@/lib/metrics";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeMeta } from "@/test-utils/api-fixtures";

vi.mock("@/lib/meta-loader", () => ({ loadMeta: vi.fn(), cancelMetaLoad: vi.fn() }));
vi.mock("@/lib/histmap/loader", () => ({ loadHistoryMap: vi.fn(), cancelHistoryMapLoad: vi.fn() }));

beforeEach(() => {
  useMapStore.setState(initialMapState);
  useHistoryStore.setState(initialHistoryState);
});

function renderPanel(props: Partial<React.ComponentProps<typeof LayersPanel>> = {}) {
  const onClose = vi.fn();
  render(<LayersPanel open explicit={false} onClose={onClose} {...props} />);
  return { onClose };
}

describe("레이어 패널", () => {
  it("제목이 이름인 보조 영역이고 배경지도 라디오 두 개가 있다", () => {
    renderPanel();

    const panel = screen.getByRole("complementary", { name: "레이어" });
    expect(panel).toHaveAttribute("id", "panel-layers");
    const group = screen.getByRole("group", { name: "배경지도" });
    expect(group).toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(2);
    expect(screen.getByRole("radio", { name: /일반 지도/ })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /배경 없음/ })).toBeInTheDocument();
  });

  it("처음에는 일반 지도가 선택되어 있다", () => {
    renderPanel();

    expect(screen.getByRole("radio", { name: /일반 지도/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /배경 없음/ })).not.toBeChecked();
  });

  it("배경 없음을 누르면 선택이 바뀌고 저장소에 반영된다", async () => {
    const user = userEvent.setup();
    renderPanel();

    await user.click(screen.getByRole("radio", { name: /배경 없음/ }));

    expect(screen.getByRole("radio", { name: /배경 없음/ })).toBeChecked();
    expect(useMapStore.getState().basemap).toBe("none");
  });

  it("키보드 방향키로 배경지도를 고를 수 있다", async () => {
    const user = userEvent.setup();
    renderPanel();

    screen.getByRole("radio", { name: /일반 지도/ }).focus();
    await user.keyboard("{ArrowDown}");

    expect(screen.getByRole("radio", { name: /배경 없음/ })).toBeChecked();
    expect(useMapStore.getState().basemap).toBe("none");
  });

  it("저장소의 선택을 그대로 보여 준다", () => {
    useMapStore.setState({ basemap: "none" });

    renderPanel();

    expect(screen.getByRole("radio", { name: /배경 없음/ })).toBeChecked();
  });

  it("닫기 버튼이 onClose를 부른다", async () => {
    const user = userEvent.setup();
    const { onClose } = renderPanel();

    await user.click(screen.getByRole("button", { name: "닫기" }));

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("닫혀 있으면 화면과 접근성 트리에서 빠진다", () => {
    renderPanel({ open: false });

    expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
    expect(document.getElementById("panel-layers")).not.toBeVisible();
  });

  it("분석 정보가 없으면 분석 레이어를 자리만 잡아 두지 않는다", () => {
    renderPanel();

    expect(screen.queryByText(/준비 중/)).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });
});

function renderWithMeta(state: Partial<ReturnType<typeof useMapStore.getState>> = {}) {
  useMapStore.setState({ metaState: { status: "ready", meta: makeMeta() }, ...state });
  renderPanel();
}

/** jsdom은 색을 rgb()로 바꿔 적는다. */
function rgb(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((start) => Number.parseInt(hex.slice(start, start + 2), 16));
  return `rgb(${r}, ${g}, ${b})`;
}

const analysisGroup = () => screen.getByRole("group", { name: /분석 결과/ });
const radio = (name: string) => within(analysisGroup()).getByRole("radio", { name });
const legend = (name: string) => screen.getByRole("list", { name: `${name} 범례` });
const legendText = (name: string) => within(legend(name)).getAllByRole("listitem").map((item) => item.textContent);

describe("분석 결과", () => {
  it("한 번에 하나만 고르는 여섯 가지가 있고 처음은 종합 위험도다", () => {
    renderWithMeta();
    const names = within(analysisGroup())
      .getAllByRole("radio")
      .map((input) => input.closest("label")?.textContent?.trim());
    expect(names).toEqual(["종합 위험도", "유형별 위험도", "환경 유사도만", "데이터 신뢰도", "예측 불확실성", "표시 안 함"]);
    expect(radio("종합 위험도")).toBeChecked();
    expect(within(analysisGroup()).getByText(/발견 확률이 아닙니다/)).toBeInTheDocument();
    expect(screen.getByText("시뮬레이션 데이터")).toBeInTheDocument();
  });

  it("지표를 바꾸면 저장소와 설명이 바뀐다", async () => {
    const user = userEvent.setup();
    renderWithMeta();

    await user.click(radio("데이터 신뢰도"));
    expect(useMapStore.getState().viewKind).toBe("confidence");
    expect(screen.getByText(/얼마나 갖춰지고 충실한지 나타냅니다/)).toBeInTheDocument();

    await user.click(radio("예측 불확실성"));
    expect(screen.getByText(/순위가 흔들리는 정도입니다/)).toBeInTheDocument();

    await user.click(radio("환경 유사도만"));
    expect(screen.getByText(/지정유산이 있는 곳과 얼마나 닮았는지 본 순위입니다/)).toBeInTheDocument();
  });

  it("유산 유형을 고르면 유형별 위험도를 보이고, 표본이 적은 유형은 알린다", async () => {
    const user = userEvent.setup();
    renderWithMeta();
    const select = screen.getByRole("combobox", { name: "유산 유형" });
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "고분·묘",
      "불교유산",
      "성곽·관아",
      "생활·생산·기타",
    ]);
    expect(screen.queryByText("표본이 적어 거리만으로 계산했습니다.")).not.toBeInTheDocument();

    await user.selectOptions(select, "fortress");

    expect(useMapStore.getState()).toMatchObject({ viewKind: "type", heritageType: "fortress" });
    expect(radio("유형별 위험도")).toBeChecked();
    expect(screen.getByText("표본이 적어 거리만으로 계산했습니다.")).toBeInTheDocument();
    expect(legend("성곽·관아 위험도")).toBeInTheDocument();
  });

  it("5단계 범례는 높은 등급부터 meta의 이름과 경계를 보이고 수면 표시를 붙인다", () => {
    renderWithMeta();
    expect(legendText("종합 위험도")).toEqual([
      "매우 높음95 이상 · 상위 5%",
      "높음85–95",
      "보통65–85",
      "낮음35–65",
      "매우 낮음35 미만",
      "분석하지 않음(수면)",
    ]);
  });

  it("신뢰도 범례는 그 지표의 경계를 쓰고 상위 비율을 적지 않는다", () => {
    renderWithMeta({ viewKind: "confidence" });
    expect(legendText("데이터 신뢰도").slice(0, 2)).toEqual(["매우 높음80 이상", "높음60–80"]);
  });

  it("연속 모드는 색 띠와 경계 눈금을 보인다", async () => {
    const user = userEvent.setup();
    renderWithMeta();
    const scale = screen.getByRole("group", { name: "색 표시 방식" });
    expect(within(scale).getByRole("button", { name: "5단계" })).toHaveAttribute("aria-pressed", "true");

    await user.click(within(scale).getByRole("button", { name: "연속" }));

    expect(useMapStore.getState().scale).toBe("continuous");
    const bar = screen.getByRole("group", { name: "종합 위험도 범례" });
    expect(within(bar).getAllByText(/^\d+$/).map((t) => Number(t.textContent)).sort((a, b) => a - b)).toEqual([
      0, 35, 65, 85, 95, 100,
    ]);
    expect(within(bar).getByText("분석하지 않음(수면)")).toBeInTheDocument();
  });

  it("5단계 범례의 색 칸은 지도에 보이는 색이고 불투명도를 따라 바뀐다", () => {
    renderWithMeta();
    const swatches = () =>
      [...legend("종합 위험도").querySelectorAll<HTMLElement>("li > span[aria-hidden]:not([data-legend])")].map(
        (node) => node.style.backgroundColor,
      );
    const expected = (opacity: number) => [...PALETTES.risk].reverse().map((color) => rgb(mapColor(color, opacity)));
    expect(swatches()).toEqual(expected(0.72));

    fireEvent.change(screen.getByRole("slider", { name: "불투명도" }), { target: { value: "40" } });

    expect(swatches()).toEqual(expected(0.4));
  });

  it("연속 색 띠도 지도에 보이는 색이고 불투명도를 따라 바뀐다", () => {
    renderWithMeta({ scale: "continuous" });
    const band = () =>
      screen.getByRole("group", { name: "종합 위험도 범례" }).querySelector<HTMLElement>("[style*='linear-gradient']")!;
    for (const color of PALETTES.risk) expect(band().style.backgroundImage).toContain(rgb(mapColor(color, 0.72)));

    act(() => useMapStore.getState().setOpacity(0.4));

    for (const color of PALETTES.risk) expect(band().style.backgroundImage).toContain(rgb(mapColor(color, 0.4)));
  });

  it("불확실성의 점무늬는 불투명도 0%에서만 사라진다", () => {
    renderWithMeta({ viewKind: "uncertainty", scale: "continuous" });
    const dots = () => screen.getByRole("group", { name: "예측 불확실성 범례" }).querySelectorAll("[data-dots]");

    act(() => useMapStore.getState().setOpacity(0.01));
    expect(dots()).toHaveLength(2);

    act(() => useMapStore.getState().setOpacity(0));
    expect(dots()).toHaveLength(0);
  });

  it("표시 안 함이면 범례와 색 설정을 감춘다", async () => {
    const user = userEvent.setup();
    renderWithMeta();
    await user.click(radio("표시 안 함"));
    expect(screen.queryByRole("list", { name: /범례/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("slider", { name: "불투명도" })).not.toBeInTheDocument();
  });

  it("불투명도를 옮기면 저장소에 반영된다", () => {
    renderWithMeta();
    const slider = screen.getByRole("slider", { name: "불투명도" });
    expect(slider).toHaveAttribute("aria-valuetext", "72%");

    fireEvent.change(slider, { target: { value: "40" } });

    expect(useMapStore.getState().opacity).toBeCloseTo(0.4);
    expect(screen.getByText("40%")).toBeInTheDocument();
  });

  it("지정구역 기호는 지도처럼 안쪽을 칠하지 않는다", () => {
    renderWithMeta();

    const label = screen.getByRole("checkbox", { name: "지정구역" }).closest("label")!;
    const shapes = [...label.querySelectorAll("rect")];
    expect(shapes.length).toBeGreaterThan(0);
    for (const shape of shapes) expect(shape).toHaveAttribute("fill", "none");
  });

  it("참고 레이어를 켜고 끈다", async () => {
    const user = userEvent.setup();
    renderWithMeta();
    const designated = screen.getByRole("checkbox", { name: "지정구역" });
    const protection = screen.getByRole("checkbox", { name: "보호구역" });
    expect(designated).toBeChecked();
    expect(protection).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "하천" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "경주시 경계" })).toBeChecked();

    await user.click(protection);
    await user.click(designated);

    expect(useMapStore.getState().references).toMatchObject({ designated: false, protection: true });
  });
});

describe("분석 정보를 받기 전과 오류", () => {
  it("불러오는 동안에는 그렇다고 알리고 레이어 설정을 보이지 않는다", () => {
    renderPanel();
    expect(screen.getByText("분석 정보를 불러오는 중입니다.")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(2);
  });

  it("분석 결과가 없으면 서버의 안내를 보이고 배경지도는 그대로 고를 수 있다", () => {
    useMapStore.setState({ metaState: { status: "error", kind: "not_ready", message: "분석을 먼저 실행해 주세요." } });
    renderPanel();
    expect(screen.getByText("분석을 먼저 실행해 주세요.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /다시 시도/ })).not.toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /일반 지도/ })).toBeEnabled();
  });

  it.each(["network", "format", "server"] as const)("%s 오류는 알리고 다시 시도할 수 있다", async (kind) => {
    const user = userEvent.setup();
    useMapStore.setState({ metaState: { status: "error", kind, message: "원인 문장" } });
    renderPanel();
    expect(screen.getByText("분석 정보를 불러오지 못했습니다.")).toBeInTheDocument();
    expect(screen.getByText("원인 문장")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "분석 정보 다시 시도" }));

    expect(loadMeta).toHaveBeenCalled();
  });

  it("받으면 바로 설정이 나타난다", () => {
    renderPanel();
    act(() => useMapStore.setState({ metaState: { status: "ready", meta: makeMeta() } }));
    expect(screen.getByRole("radio", { name: "종합 위험도" })).toBeInTheDocument();
  });
});

describe("과거 지도", () => {
  const history = () => screen.getByRole("group", { name: "과거 지도" });
  const follows = (first: Element, second: Element) =>
    (first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;

  it("참고 레이어와 배경지도 사이에 있고, 분석 결과의 불투명도와 따로 조절한다", async () => {
    const user = userEvent.setup();
    useHistoryStore.setState({ load: { status: "ready", map: makeHistoryMap() } });
    renderWithMeta();

    expect(follows(screen.getByRole("group", { name: messages.references.baseLegend }), history())).toBe(true);
    expect(follows(history(), screen.getByRole("group", { name: "배경지도" }))).toBe(true);
    await user.click(within(history()).getByRole("checkbox"));
    expect(screen.getByRole("slider", { name: "과거 지도 불투명도" })).toHaveValue("70");
    expect(screen.getByRole("slider", { name: "불투명도" })).toHaveValue("72");
  });

  it("분석 결과가 없어도 쓸 수 있다", async () => {
    const user = userEvent.setup();
    useMapStore.setState({ metaState: { status: "error", kind: "not_ready", message: "분석 결과가 아직 없습니다." } });
    useHistoryStore.setState({ load: { status: "ready", map: makeHistoryMap() } });
    renderPanel();

    await user.click(within(history()).getByRole("checkbox"));

    expect(useHistoryStore.getState().shown).toBe(true);
    expect(screen.getByRole("slider", { name: "과거 지도 불투명도" })).toBeInTheDocument();
  });

  it("만들지 않았으면 묶음이 없다", () => {
    useHistoryStore.setState({ load: { status: "absent" } });
    renderWithMeta();

    expect(screen.queryByRole("group", { name: "과거 지도" })).not.toBeInTheDocument();
  });
});
