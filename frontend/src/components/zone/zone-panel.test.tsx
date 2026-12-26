import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/lib/api";
import { ApiError, analyzeZone, type PolygonGeometry, type ZoneAnalysis } from "@/lib/api";
import { ZoneDock } from "@/components/zone/zone-dock";
import { ZonePanel } from "@/components/zone/zone-panel";
import { setLanguage } from "@/lib/i18n/language";
import { readReport, reportIdFromHash } from "@/lib/report/handoff";
import { reportMessages } from "@/lib/report/messages";
import type { ConditionField, ConditionForm } from "@/lib/zone/conditions";
import { initialDrawState, useDrawStore } from "@/lib/zone/draw-store";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE, deferred } from "@/lib/zone/testing";
import { makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { installMatchMedia } from "@/test-utils/match-media";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof Api>();
  return { ...original, analyzeZone: vi.fn(original.analyzeZone) };
});

const analyze = vi.mocked(analyzeZone);
const state = () => useZoneStore.getState();

beforeEach(() => {
  state().reset();
  window.localStorage.clear();
  analyze.mockReset();
  analyze.mockResolvedValue(makeZoneAnalysis());
});

function renderPanel(props: Partial<ComponentProps<typeof ZonePanel>> = {}) {
  const handlers = {
    onShowOnMap: vi.fn(),
    onOpenCell: vi.fn(),
    getMapCenter: vi.fn(() => ({ lon: 129.3, lat: 35.9 })),
  };
  const view = render(<ZonePanel meta={makeMeta()} {...handlers} {...props} />);
  return { ...view, ...handlers, user: userEvent.setup() };
}

/** 저장해 둔 것처럼 구역을 만들고 조건을 채운다. */
function seedZone(geometry = SQUARE, form: Partial<ConditionForm> = { developmentType: "housing" }): string {
  state().load(window.localStorage);
  const id = state().addZone(geometry)!;
  for (const [field, value] of Object.entries(form)) state().setCondition(id, field as ConditionField, value as never);
  return id;
}

const results = () => screen.getByRole("region", { name: "분석 결과" });
const queryResults = () => screen.queryByRole("region", { name: "분석 결과" });
const analyzeButton = () => screen.getByRole("button", { name: /^분석/ });

async function analyzeSeeded(overrides: Partial<ZoneAnalysis> = {}, props: Partial<ComponentProps<typeof ZonePanel>> = {}) {
  analyze.mockResolvedValue(makeZoneAnalysis(overrides));
  const id = seedZone();
  const view = renderPanel(props);
  await view.user.click(analyzeButton());
  await screen.findByRole("region", { name: "분석 결과" });
  return { ...view, id };
}

describe("개발 구역 패널: 빈 상태", () => {
  it("구역이 없으면 만드는 방법과 저장 위치를 알리고 조건 입력은 두지 않는다", () => {
    renderPanel();

    expect(screen.getByText("아직 만든 구역이 없습니다. 좌표를 넣거나 파일에서 가져와 만들어 주세요.")).toBeVisible();
    expect(screen.getByText("이 브라우저에만 저장되며 서버에는 저장되지 않습니다.")).toBeVisible();
    expect(screen.queryByRole("button", { name: /^분석/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /그리기/ })).not.toBeInTheDocument();
    expect(queryResults()).not.toBeInTheDocument();
  });

  it("그리기를 시작할 수 있으면 버튼 세 개를 두고, 누르면 방식을 넘긴다", async () => {
    const onStartDrawing = vi.fn();
    const { user } = renderPanel({ onStartDrawing });

    expect(screen.getByText("아직 만든 구역이 없습니다. 지도에 그리거나, 좌표를 넣거나, 파일에서 가져와 만들어 주세요.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "다각형 그리기" }));
    await user.click(screen.getByRole("button", { name: "원형 그리기" }));
    await user.click(screen.getByRole("button", { name: "자유형 그리기" }));

    expect(onStartDrawing.mock.calls).toEqual([["polygon"], ["circle"], ["freehand"]]);
  });

  it("지도가 있으면 선택한 구역에 모양 고치기 버튼을 두고, 누르면 그 구역을 넘긴다", async () => {
    const id = seedZone();
    const onEditShape = vi.fn();
    const { user, rerender } = renderPanel({ onEditShape });

    await user.click(screen.getByRole("button", { name: "모양 고치기" }));
    expect(onEditShape).toHaveBeenCalledExactlyOnceWith(id);

    rerender(<ZonePanel meta={null} onShowOnMap={vi.fn()} onOpenCell={vi.fn()} getMapCenter={() => null} />);
    expect(screen.queryByRole("button", { name: "모양 고치기" })).not.toBeInTheDocument();
  });

  it("구멍이 있는 구역은 모양 고치기 대신 고칠 수 없다고 적고, 분석은 할 수 있다", async () => {
    const holed: PolygonGeometry = {
      type: "Polygon",
      coordinates: [
        SQUARE.coordinates[0]!,
        [[129.301, 35.9005], [129.301, 35.9015], [129.302, 35.9015], [129.302, 35.9005], [129.301, 35.9005]],
      ],
    };
    seedZone(holed);
    const onEditShape = vi.fn();
    const { user } = renderPanel({ onEditShape });

    expect(screen.getByText("구멍이 있는 구역은 지도에서 모양을 고칠 수 없습니다.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "모양 고치기" })).not.toBeInTheDocument();

    await user.click(analyzeButton());

    expect(await screen.findByRole("region", { name: "분석 결과" })).toBeVisible();
    expect(analyze.mock.calls[0]![0].geometry.coordinates).toEqual(holed.coordinates);
  });
});

describe("개발 구역 패널: 만들고 분석하기", () => {
  it("키보드만으로 좌표를 넣어 구역을 만들고 분석한다", async () => {
    const { user } = renderPanel();
    screen.getByRole("button", { name: "주소나 좌표로 만들기" }).focus();
    await user.keyboard("{Enter}");

    await user.tab();
    expect(screen.getByRole("textbox", { name: "주소로 찾기" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "찾기" })).toHaveFocus();
    await user.tab();
    expect(screen.getByLabelText("중심 경도")).toHaveFocus();
    await user.keyboard("129.3");
    await user.tab();
    await user.keyboard("35.9");
    await user.tab();
    expect(screen.getByRole("button", { name: "지도 중심 좌표로 채우기" })).toHaveFocus();
    await user.tab();
    await user.keyboard("300");
    await user.tab();
    await user.keyboard("200{Enter}");

    expect(screen.getByRole("button", { name: "구역 1" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("heading", { level: 3, name: "개발 조건" })).toBeVisible();

    await user.selectOptions(screen.getByLabelText("개발 유형"), "housing");
    analyzeButton().focus();
    await user.keyboard("{Enter}");

    expect(await screen.findByText("시험용 권고 문장입니다.")).toBeVisible();
  });

  it("분석하기 전에는 화면 계산값을, 분석한 뒤에는 서버의 값을 보인다", async () => {
    seedZone();
    const { user } = renderPanel();
    const conditions = screen.getByRole("group", { name: "선택한 구역" });

    expect(conditions).toHaveTextContent("화면 계산값");
    await user.click(analyzeButton());

    expect(await screen.findByRole("region", { name: "분석 결과" })).toBeVisible();
    expect(conditions).toHaveTextContent("52,340㎡");
    expect(conditions).toHaveTextContent("980m");
    expect(conditions).toHaveTextContent("분석 결과");
    expect(conditions).not.toHaveTextContent("화면 계산값");
  });

  it("분석하는 동안 버튼이 알리고, 다시 누르면 앞의 요청을 취소한다", async () => {
    const calls: ReturnType<typeof deferred<ZoneAnalysis>>[] = [];
    analyze.mockImplementation(() => {
      const call = deferred<ZoneAnalysis>();
      calls.push(call);
      return call.promise;
    });
    seedZone();
    const { user } = renderPanel();

    await user.click(analyzeButton());
    expect(analyzeButton()).toHaveTextContent("분석 중");
    expect(analyzeButton()).toHaveAttribute("aria-busy", "true");
    expect(analyzeButton()).toBeEnabled();
    expect(screen.getByText("분석 중입니다. 다시 누르면 새로 요청합니다.")).toBeVisible();

    await user.click(analyzeButton());

    expect(analyze.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
    expect(analyze).toHaveBeenCalledTimes(2);
    calls[1]!.resolve(makeZoneAnalysis());
    expect(await screen.findByRole("region", { name: "분석 결과" })).toBeVisible();
    expect(analyzeButton()).toHaveAttribute("aria-busy", "false");
    expect(analyzeButton()).toHaveTextContent("분석하기");
  });

  it("입력에 오류가 있으면 보내지 않고 첫 오류 칸으로 옮긴다", async () => {
    seedZone(SQUARE, { buildingArea: "-1" });
    const { user } = renderPanel();

    await user.click(analyzeButton());

    expect(analyze).not.toHaveBeenCalled();
    expect(screen.getByLabelText("개발 유형")).toHaveFocus();
    expect(screen.getByLabelText("개발 유형")).toHaveAccessibleDescription("개발 유형을 골라 주세요.");
    expect(screen.getByLabelText("건축면적(㎡)")).toHaveAttribute("aria-invalid", "true");
  });

  it("실제 통신 모듈로 받은 응답을 보인다", async () => {
    analyze.mockReset();
    const fetchFn = vi.fn<typeof fetch>(
      async () => new Response(JSON.stringify(makeZoneAnalysis()), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchFn);
    seedZone(SQUARE, { developmentType: "housing", buildingArea: "12,000" });
    const { user } = renderPanel();

    await user.click(analyzeButton());

    expect(await screen.findByText("시험용 권고 문장입니다.")).toBeVisible();
    const [url, init] = fetchFn.mock.calls[0]!;
    expect(url).toBe("/api/v1/zones/analyze");
    expect(JSON.parse(String(init?.body))).toMatchObject({
      name: "구역 1",
      buffer_m: 500,
      conditions: { development_type: "housing", building_area_m2: 12_000, floors_above: null },
    });
  });
});

describe("개발 구역 패널: 결과", () => {
  it("정해진 순서로 묶음을 보인다", async () => {
    await analyzeSeeded();

    expect(within(results()).getAllByRole("heading", { level: 3 }).map((heading) => heading.textContent)).toEqual([
      "조사 우선순위 의견",
      "구역",
      "위험도",
      "데이터 신뢰도",
      "예측 불확실성",
      "주변 500m와 비교",
      "유형별 결과",
      "지정유산",
      "개발 조건에 따른 영향",
      "확인할 사항",
      "한계와 출처",
    ]);
  });

  it("경고는 맨 위에, 의견보다 앞에 서버 문장 그대로 보인다", async () => {
    await analyzeSeeded({
      warnings: [
        { code: "zone_partly_water", message: "구역에 분석하지 않은 수면이 1,340㎡ 있습니다." },
        { code: "far_from_known_sites", message: "가장 가까운 지정·보호구역이 3km보다 멉니다." },
      ],
    });

    const warning = within(results()).getByText("구역에 분석하지 않은 수면이 1,340㎡ 있습니다.");
    const second = within(results()).getByText("가장 가까운 지정·보호구역이 3km보다 멉니다.");
    const opinion = within(results()).getByRole("heading", { name: "조사 우선순위 의견" });

    expect(warning.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(second.compareDocumentPosition(opinion) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("의견과 보충 설명은 그대로 보이고, 참고 의견이라고 적는다", async () => {
    await analyzeSeeded();

    const box = within(results()).getByRole("heading", { name: "조사 우선순위 의견" }).closest("section")!;
    expect(box).toHaveTextContent("시험용 권고 문장입니다.");
    expect(box).toHaveTextContent("시험용 권고 설명입니다.");
    expect(box).toHaveTextContent("참고 의견이며 법적 판단이 아닙니다.");
    // 수면이 있어 분석한 비율을 함께 적는다(51,000 ÷ 52,340.5 = 97.43…%).
    expect(box).toHaveTextContent("그린 구역 가운데 97.4%를 분석했습니다.");
  });

  it("분석한 것이 절반이 안 되면 제목을 바꾸고 비율을 같은 상자에 적는다", async () => {
    const base = makeZoneAnalysis();
    await analyzeSeeded({
      zone: { ...base.zone, analyzed_area_m2: 209.4, excluded_area_m2: 0, outside_area_m2: 52_131.1 },
    });

    const box = within(results()).getByRole("heading", { name: "분석한 부분의 결과" }).closest("section")!;
    expect(box).toHaveTextContent("그린 구역 가운데 0.4%를 분석했습니다.");
    expect(box).toHaveTextContent("시험용 권고 문장입니다.");
    expect(within(results()).queryByRole("heading", { name: "조사 우선순위 의견" })).not.toBeInTheDocument();
  });

  it("전부 분석했으면 비율 문장이 없다", async () => {
    const base = makeZoneAnalysis();
    await analyzeSeeded({
      zone: { ...base.zone, analyzed_area_m2: 52_340.5, excluded_area_m2: 0, outside_area_m2: 0 },
      warnings: [],
    });

    expect(results()).not.toHaveTextContent("그린 구역 가운데");
  });

  it("'준비 중' 같은 자리는 만들지 않는다", async () => {
    await analyzeSeeded();

    expect(screen.queryByText(/준비 중/)).not.toBeInTheDocument();
  });

  it("최고 점수 격자 보기는 그 격자를 넘긴다", async () => {
    const { user, onOpenCell } = await analyzeSeeded();

    await user.click(screen.getByRole("button", { name: "최고 점수 격자 보기" }));

    expect(onOpenCell).toHaveBeenCalledWith("100m_E1000000_N1700000");
  });

  it("서버 문장은 고치지 않는다", async () => {
    const base = makeZoneAnalysis();
    await analyzeSeeded({
      recommendation: {
        key: "consult_first",
        text: "계획을 확정하기 전에 관할 기관과 먼저 협의하세요.",
        notes: ["신뢰도가 낮은 면적이 절반을 넘습니다."],
      },
      checks: [{ ...base.checks[0]!, detail: "그린 구역이 52,340㎡로 3만㎡ 이상입니다." }],
      limitations: ["위험도는 유적 발견 확률이 아닙니다."],
    });

    for (const text of [
      "계획을 확정하기 전에 관할 기관과 먼저 협의하세요.",
      "신뢰도가 낮은 면적이 절반을 넘습니다.",
      "그린 구역이 52,340㎡로 3만㎡ 이상입니다.",
      "위험도는 유적 발견 확률이 아닙니다.",
    ]) {
      expect(within(results()).getByText(text)).toBeVisible();
    }
  });
});

describe("개발 구역 패널: 오래된 결과", () => {
  const STALE = "구역이나 조건이 바뀌었습니다. 다시 분석하세요.";

  it("조건이 바뀌면 알리고 결과를 흐리게 한다", async () => {
    const { user } = await analyzeSeeded();
    expect(results().querySelector("[data-stale='true']")).toBeNull();

    await user.type(screen.getByLabelText("건축면적(㎡)"), "100");

    expect(within(results()).getByText(STALE)).toBeVisible();
    const dimmed = results().querySelector("[data-stale='true']")!;
    expect(dimmed).toHaveTextContent("시험용 권고 문장입니다.");
    expect(dimmed).not.toHaveTextContent(STALE);
    expect(dimmed).toHaveTextContent("이전 결과");
  });

  it("같은 값으로 되돌리면 다시 새 결과다", async () => {
    const { user } = await analyzeSeeded();

    await user.type(screen.getByLabelText("지상 층수"), "3");
    expect(within(results()).getByText(STALE)).toBeVisible();
    await user.clear(screen.getByLabelText("지상 층수"));

    expect(within(results()).queryByText(STALE)).not.toBeInTheDocument();
  });

  it("도형이 바뀌어도 알린다", async () => {
    const { id } = await analyzeSeeded();

    state().updateGeometry(id, OTHER_SQUARE);

    expect(await within(results()).findByText(STALE)).toBeVisible();
  });

  it("이름만 바꾸면 오래된 결과가 아니다", async () => {
    const { id } = await analyzeSeeded();

    state().renameZone(id, "새 이름");

    expect(await screen.findByRole("button", { name: "새 이름" })).toBeVisible();
    expect(within(results()).queryByText(STALE)).not.toBeInTheDocument();
  });
});

describe("개발 구역 패널: 보고서 링크", () => {
  const reportLink = () => screen.getByRole("link", { name: reportMessages.link.label });
  const queryReportLink = () => screen.queryByRole("link", { name: reportMessages.link.label });

  /** 링크를 눌렀을 때 저장해 새 탭에 넘기는 자료 */
  function clickedReport() {
    fireEvent.click(reportLink());
    const href = reportLink().getAttribute("href") ?? "";
    return readReport(window.localStorage, reportIdFromHash(href.slice(href.indexOf("#"))));
  }

  it("분석하기 전에는 없고, 분석하면 조사 우선순위 의견 바로 아래에 둔다", async () => {
    seedZone();
    const { user } = renderPanel();
    expect(queryReportLink()).not.toBeInTheDocument();

    await user.click(analyzeButton());
    await screen.findByRole("region", { name: "분석 결과" });

    const opinion = within(results()).getByRole("heading", { name: "조사 우선순위 의견" }).closest("section")!;
    const details = within(results()).getByRole("heading", { name: "구역" });
    expect(opinion.compareDocumentPosition(reportLink()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(reportLink().compareDocumentPosition(details) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(reportLink()).toHaveAttribute("target", "_blank");
  });

  it("결과가 오래되면 없애고, 같은 조건으로 되돌리면 다시 둔다", async () => {
    const { user } = await analyzeSeeded();
    expect(reportLink()).toBeVisible();

    await user.type(screen.getByLabelText("지상 층수"), "3");
    expect(queryReportLink()).not.toBeInTheDocument();

    await user.clear(screen.getByLabelText("지상 층수"));
    expect(reportLink()).toBeVisible();
  });

  it("이름을 바꾸면 새 이름을 넘긴다", async () => {
    const { id } = await analyzeSeeded();
    expect(clickedReport()).toMatchObject({ status: "ready", input: { zone: { name: "구역 1" } } });

    act(() => state().renameZone(id, "새 이름"));

    expect(clickedReport()).toMatchObject({ status: "ready", input: { zone: { name: "새 이름" } } });
  });

  it("다시 분석하면 새 결과를 넘긴다", async () => {
    const first = makeZoneAnalysis();
    const second = makeZoneAnalysis({
      recommendation: { ...first.recommendation, text: "다시 분석한 결과의 의견입니다." },
    });
    const { user } = await analyzeSeeded();
    expect(clickedReport()).toMatchObject({ input: { analysis: { recommendation: first.recommendation } } });

    analyze.mockResolvedValue(second);
    await user.type(screen.getByLabelText("지상 층수"), "3");
    await user.click(analyzeButton());
    await within(results()).findByText("다시 분석한 결과의 의견입니다.");

    expect(clickedReport()).toMatchObject({
      input: { analysis: { recommendation: second.recommendation }, request: { conditions: { floors_above: 3 } } },
    });
  });

  it("지도에서 그리거나 고치는 동안에는 누를 수 없다", async () => {
    seedZone();
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<ZoneDock open explicit onClose={onClose} onShowOnMap={vi.fn()} onOpenCell={vi.fn()} />);
    await user.click(analyzeButton());
    await screen.findByRole("region", { name: "분석 결과" });
    expect(reportLink().closest("[inert]")).toBeNull();

    act(() => useDrawStore.setState({ session: { type: "draw", shape: "polygon" } }));

    // 패널을 잠그는 `inert`는 jsdom이 따르지 않으므로 그 안에 있는지만 본다.
    expect(reportLink().closest("[inert]")).not.toBeNull();
    act(() => useDrawStore.setState(initialDrawState()));
  });
});

describe("개발 구역 패널: 구역 비교 버튼", () => {
  it("구역 목록 아래에 두고, 오래되지 않은 결과가 둘일 때만 누를 수 있다", async () => {
    const first = seedZone(SQUARE);
    const second = seedZone(OTHER_SQUARE);
    renderPanel();
    const compare = () => screen.getByRole("button", { name: "구역 비교" });
    const list = screen.getByRole("heading", { name: "만든 구역" }).closest("section")!;
    const drawing = screen.getByRole("heading", { name: "새 구역" });

    expect(list.compareDocumentPosition(compare()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(compare().compareDocumentPosition(drawing) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(compare()).toBeDisabled();
    expect(compare()).toHaveAccessibleDescription("분석한 구역이 둘 이상이면 비교할 수 있습니다");

    await act(() => state().analyze(first));
    expect(compare()).toBeDisabled();
    await act(() => state().analyze(second));
    expect(compare()).toBeEnabled();

    act(() => state().setCondition(second, "developmentType", "road"));
    expect(compare()).toBeDisabled();
  });
});

describe("개발 구역 패널: 상태 유지", () => {
  it("패널이 사라졌다 돌아와도 입력과 결과가 남는다", async () => {
    const { user, unmount } = await analyzeSeeded();
    await user.type(screen.getByLabelText("굴착 깊이(m)"), "8");
    await user.click(screen.getByRole("button", { name: "주소나 좌표로 만들기" }));
    await user.type(screen.getByLabelText("중심 경도"), "129.2");
    unmount();

    renderPanel();

    expect(screen.getByLabelText("굴착 깊이(m)")).toHaveValue("8");
    expect(screen.getByLabelText("개발 유형")).toHaveValue("housing");
    expect(screen.getByLabelText("중심 경도")).toHaveValue("129.2");
    expect(results()).toHaveTextContent("시험용 권고 문장입니다.");
  });

  it("구역마다 결과가 따로 남는다", async () => {
    analyze.mockResolvedValue(makeZoneAnalysis({ law_checked_on: "2026-12-20" }));
    const first = seedZone();
    const second = seedZone(OTHER_SQUARE, { developmentType: "road" });
    const { user } = renderPanel();
    await user.click(analyzeButton());
    await screen.findByRole("region", { name: "분석 결과" });

    await user.click(screen.getByRole("button", { name: "구역 1" }));
    expect(queryResults()).not.toBeInTheDocument();
    expect(screen.getByLabelText("개발 유형")).toHaveValue("housing");
    await user.click(screen.getByRole("button", { name: "구역 2" }));

    expect(results()).toBeVisible();
    expect(screen.getByLabelText("개발 유형")).toHaveValue("road");
    expect(first).not.toBe(second);
  });
});

describe("개발 구역 패널: 실패", () => {
  it("서버가 거절하면 서버의 문장과 이유를 보이고 구역은 남긴다", async () => {
    analyze.mockRejectedValue(
      new ApiError("server", "구역 모양이 올바르지 않습니다.", {
        status: 422,
        code: "zone_invalid_geometry",
        details: { reason: "선이 서로 교차합니다." },
      }),
    );
    seedZone();
    const { user } = renderPanel();

    await user.click(analyzeButton());

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("구역 모양이 올바르지 않습니다.");
    expect(alert).toHaveTextContent("선이 서로 교차합니다.");
    expect(within(alert).queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "구역 1" })).toBeVisible();
    expect(queryResults()).not.toBeInTheDocument();
  });

  it("통신 오류는 다시 시도할 수 있다", async () => {
    analyze.mockRejectedValueOnce(new ApiError("network", "서버에 연결하지 못했습니다."));
    seedZone();
    const { user } = renderPanel();
    await user.click(analyzeButton());

    await user.click(within(await screen.findByRole("alert")).getByRole("button", { name: "다시 시도" }));

    expect(await screen.findByRole("region", { name: "분석 결과" })).toBeVisible();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(analyze).toHaveBeenCalledTimes(2);
  });

  it("실패해도 앞의 결과는 남는다", async () => {
    const { user } = await analyzeSeeded();
    analyze.mockRejectedValue(new ApiError("timeout", "응답이 늦습니다."));

    await user.click(analyzeButton());

    expect(await screen.findByRole("alert")).toHaveTextContent("응답이 늦습니다.");
    expect(results()).toHaveTextContent("시험용 권고 문장입니다.");
  });
});

describe("개발 구역 패널: 알림", () => {
  it("분석을 마치면 화면 낭독기에 알린다", async () => {
    await analyzeSeeded();

    expect(screen.getAllByRole("status").map((node) => node.textContent)).toContain("분석 결과가 나왔습니다.");
  });
});

describe("개발 구역 패널: 목록", () => {
  it("저장해 둔 구역은 화면에 붙은 뒤에 읽어 보인다", () => {
    seedZone();
    state().reset();

    renderPanel();

    expect(screen.getByRole("button", { name: "구역 1" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("구역 1/10개")).toBeVisible();
  });

  it("이름을 바꾼다. 마치면 초점이 버튼으로 돌아온다", async () => {
    seedZone();
    const { user } = renderPanel();

    await user.click(screen.getByRole("button", { name: "이름 바꾸기" }));
    const input = screen.getByLabelText("구역 이름");
    expect(input).toHaveFocus();
    expect(input).toHaveValue("구역 1");
    await user.clear(input);
    await user.click(screen.getByRole("button", { name: "저장" }));
    expect(input).toHaveAccessibleDescription("이름은 1–50자로 넣어 주세요.");

    await user.type(input, "  첨성대 둘레  {Enter}");

    expect(screen.getByRole("button", { name: "첨성대 둘레" })).toBeVisible();
    expect(screen.getByRole("button", { name: "이름 바꾸기" })).toHaveFocus();
  });

  it("Escape로 이름 바꾸기를 그만둔다", async () => {
    seedZone();
    const { user } = renderPanel();
    await user.click(screen.getByRole("button", { name: "이름 바꾸기" }));

    await user.type(screen.getByLabelText("구역 이름"), "x{Escape}");

    expect(screen.queryByLabelText("구역 이름")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "구역 1" })).toBeVisible();
  });

  it("삭제는 한 번 더 확인한다", async () => {
    seedZone();
    const { user } = renderPanel();

    await user.click(screen.getByRole("button", { name: "삭제" }));
    expect(screen.getByText("이 구역을 삭제할까요? 되돌릴 수 없습니다.")).toBeVisible();
    expect(screen.getByRole("button", { name: "취소" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(state().zones).toHaveLength(1);
    expect(screen.getByRole("button", { name: "삭제" })).toHaveFocus();

    await user.click(screen.getByRole("button", { name: "삭제" }));
    await user.click(screen.getByRole("button", { name: "삭제하기" }));

    expect(state().zones).toEqual([]);
    expect(screen.getByRole("heading", { name: "만든 구역" })).toHaveFocus();
    expect(screen.queryByRole("button", { name: /^분석/ })).not.toBeInTheDocument();
  });

  it("지도에서 보기는 구역의 범위를 넘긴다", async () => {
    seedZone();
    const { user, onShowOnMap } = renderPanel();

    await user.click(screen.getByRole("button", { name: "지도에서 보기" }));

    expect(onShowOnMap).toHaveBeenCalledWith([129.3, 35.9, 129.303, 35.902]);
  });

  it("읽지 못해 버린 것이 있으면 알린다", () => {
    window.localStorage.setItem("chigis.zones.v1", "{broken");

    renderPanel();

    expect(screen.getByText("저장해 둔 내용 가운데 읽지 못한 것은 버렸습니다.")).toBeVisible();
  });

  it("저장할 수 없으면 알린다", () => {
    const spy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("가득 참", "QuotaExceededError");
    });
    seedZone();

    renderPanel();

    expect(screen.getByText("이 브라우저에 저장하지 못했습니다. 새로 고치면 구역이 사라질 수 있습니다.")).toBeVisible();
    expect(screen.getByRole("button", { name: "구역 1" })).toBeVisible();
    spy.mockRestore();
  });

  it("10개가 차면 더 만들 수 없다고 알린다", async () => {
    for (let index = 0; index < 10; index += 1) seedZone();
    const { user } = renderPanel({ onStartDrawing: vi.fn() });

    expect(screen.getByText("구역은 10개까지 만들 수 있습니다. 하나를 지운 뒤 만들어 주세요.")).toBeVisible();
    expect(screen.getByRole("button", { name: "다각형 그리기" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "주소나 좌표로 만들기" }));
    expect(screen.getByRole("button", { name: "사각형 만들기" })).toBeDisabled();
  });
});

describe("개발 구역 패널: 좌표로 만들기", () => {
  async function openForm(props: Partial<ComponentProps<typeof ZonePanel>> = {}) {
    const view = renderPanel(props);
    await view.user.click(screen.getByRole("button", { name: "주소나 좌표로 만들기" }));
    return view;
  }

  it("빈칸이면 칸마다 이유를 보이고 첫 칸으로 옮긴다", async () => {
    const { user } = await openForm();

    await user.click(screen.getByRole("button", { name: "사각형 만들기" }));

    expect(screen.getByLabelText("중심 경도")).toHaveFocus();
    expect(screen.getByLabelText("중심 경도")).toHaveAccessibleDescription("중심 경도를 넣어 주세요.");
    expect(screen.getByLabelText("중심 위도")).toHaveAccessibleDescription("중심 위도를 넣어 주세요.");
    expect(screen.getByLabelText("가로(동서, m)")).toHaveAccessibleDescription("가로 길이를 넣어 주세요.");
    expect(screen.getByLabelText("세로(남북, m)")).toHaveAttribute("aria-invalid", "true");
    expect(state().zones).toEqual([]);
  });

  it("경주시 범위 밖과 숫자가 아닌 값을 알린다. 범위는 분석 정보의 것이다", async () => {
    const { user } = await openForm();
    await user.type(screen.getByLabelText("중심 경도"), "127");
    await user.type(screen.getByLabelText("중심 위도"), "북위");

    await user.click(screen.getByRole("button", { name: "사각형 만들기" }));

    expect(screen.getByLabelText("중심 경도")).toHaveAccessibleDescription(
      "경주시 범위(128.97–129.56) 안의 경도를 넣어 주세요.",
    );
    expect(screen.getByLabelText("중심 위도")).toHaveAccessibleDescription("숫자로 넣어 주세요.");

    await user.clear(screen.getByLabelText("중심 경도"));
    await user.type(screen.getByLabelText("중심 경도"), "129.3");

    expect(screen.getByLabelText("중심 경도")).not.toHaveAttribute("aria-invalid");
  });

  it("지도 중심으로 채운다. 알 수 없으면 알린다", async () => {
    const getMapCenter = vi.fn<() => { lon: number; lat: number } | null>(() => null);
    const { user } = await openForm({ getMapCenter });

    await user.click(screen.getByRole("button", { name: "지도 중심 좌표로 채우기" }));
    expect(screen.getByText("지도의 중심을 알 수 없습니다. 잠시 뒤에 다시 눌러 주세요.")).toBeVisible();

    getMapCenter.mockReturnValue({ lon: 129.21904, lat: 35.834589 });
    await user.click(screen.getByRole("button", { name: "지도 중심 좌표로 채우기" }));

    expect(screen.getByLabelText("중심 경도")).toHaveValue("129.219040");
    expect(screen.getByLabelText("중심 위도")).toHaveValue("35.834589");
    expect(screen.queryByText("지도의 중심을 알 수 없습니다. 잠시 뒤에 다시 눌러 주세요.")).not.toBeInTheDocument();
  });

  it("만들면 입력 칸을 접고 새 구역으로 초점을 옮긴 뒤 알린다", async () => {
    const { user } = await openForm();
    await user.type(screen.getByLabelText("중심 경도"), "129.3");
    await user.type(screen.getByLabelText("중심 위도"), "35.9");
    await user.type(screen.getByLabelText("가로(동서, m)"), "300");
    await user.type(screen.getByLabelText("세로(남북, m)"), "200");

    await user.click(screen.getByRole("button", { name: "사각형 만들기" }));

    expect(screen.getByRole("button", { name: "주소나 좌표로 만들기" })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("heading", { name: "선택한 구역" })).toHaveFocus();
    expect(screen.getAllByRole("status").map((node) => node.textContent)).toContain("사각형 구역을 만들었습니다.");
    expect(screen.getByRole("group", { name: "선택한 구역" })).toHaveTextContent("면적 60,000㎡");
    expect(screen.getByRole("group", { name: "선택한 구역" })).toHaveTextContent("둘레 1.0km");
  });
});

describe("개발 구역 패널: 조건 입력", () => {
  it("오류는 분석을 눌러 본 뒤에 보이고, 고치면 지운다", async () => {
    seedZone();
    const { user } = renderPanel();
    const field = screen.getByLabelText("지상 층수");

    // 칸을 떠날 때 오류를 띄우면 아래의 버튼이 밀려 첫 누름이 먹히지 않는다.
    await user.type(field, "1.5");
    await user.tab();
    expect(field).not.toHaveAttribute("aria-invalid");

    await user.click(analyzeButton());
    expect(field).toHaveFocus();
    expect(field).toHaveAccessibleDescription("0–200 사이의 정수로 넣어 주세요.");

    await user.clear(field);
    await user.type(field, "2");
    expect(field).not.toHaveAttribute("aria-invalid");
  });

  it("면적 칸은 가정 설명을 함께 읽고, 층수는 계산에 쓰지 않는다고 적는다", () => {
    seedZone();
    renderPanel();

    for (const label of ["건축면적(㎡)", "도로·기반시설 면적(㎡)"]) {
      expect(screen.getByLabelText(label)).toHaveAccessibleDescription(
        /건축면적과 도로·기반시설 면적을 모두 비우면 구역에서 분석한 육지 전체를 굴착한다고 가정합니다/,
      );
    }
    expect(screen.getByText("층수는 계산에 쓰지 않고 보고서에만 적습니다.")).toBeVisible();
    expect(screen.getByLabelText("주변 거리(m)")).toHaveValue("500");
  });
});

describe("개발 구역 패널: 결과의 여러 모양", () => {
  const boxOf = (name: string) => within(results()).getByRole("heading", { name }).closest("section")!;

  it("시뮬레이션 데이터면 의견 상자에 표시하고, 실제 자료면 붙이지 않는다", async () => {
    const view = await analyzeSeeded();
    expect(boxOf("조사 우선순위 의견")).toHaveTextContent("시뮬레이션 데이터");
    view.unmount();
    state().reset();
    window.localStorage.clear();
    const base = makeZoneAnalysis();

    await analyzeSeeded({ analysis: { ...base.analysis, data_status: "real" } });

    expect(boxOf("조사 우선순위 의견")).not.toHaveTextContent("시뮬레이션 데이터");
    expect(boxOf("한계와 출처")).toHaveTextContent("분석 자료 상태실제 자료");
  });

  it("둘레에 분석할 육지가 없으면 비교하지 않는다", async () => {
    await analyzeSeeded({
      surroundings: {
        buffer_m: 100,
        area_m2: 0,
        risk: null,
        environment: null,
        types: null,
        confidence: null,
        uncertainty: null,
      },
    });

    expect(boxOf("주변 100m와 비교")).toHaveTextContent("둘레에 분석할 육지가 없습니다.");
    expect(within(boxOf("주변 100m와 비교")).queryByRole("table")).not.toBeInTheDocument();
  });

  it("구역 안과 둘레를 같은 막대와 표로 비교한다", async () => {
    await analyzeSeeded();
    const box = boxOf("주변 500m와 비교");

    for (const label of ["구역 안 위험도", "주변 500m 위험도", "구역 안 신뢰도", "주변 500m 불확실성"]) {
      expect(within(box).getByRole("list", { name: label })).toBeVisible();
    }
    expect(within(box).getByRole("row", { name: "신뢰도 가장 낮은 값 51.0 51.0" })).toBeVisible();
  });

  it("지정유산은 겹침, 가까운 순서, 가장 가까운 것을 보인다", async () => {
    const base = makeZoneAnalysis();
    const near = base.heritage.nearby[0]!;
    await analyzeSeeded({
      heritage: {
        overlaps: [],
        nearby: [
          { ...near, code: "3", name: "먼 유산", distance_m: 450 },
          { ...near, code: "2", name: "가까운 유산", distance_m: 30, type: null, era: null },
        ],
        nearest: null,
      },
    });
    const box = boxOf("지정유산");

    expect(box).toHaveTextContent("겹치는 지정·보호구역이 없습니다.");
    expect(within(box).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "가까운 유산보물 · 보호구역 · 시대 자료 없음30m",
      "먼 유산보물 · 보호구역 · 불교유산 · 통일신라450m",
    ]);
    expect(box).toHaveTextContent("지정·보호구역 자료가 없어 알 수 없습니다.");
  });

  it("영향은 가정과 범위를 보이고, 부피가 없으면 줄을 두지 않는다", async () => {
    const base = makeZoneAnalysis();
    await analyzeSeeded({
      impact: {
        ...base.impact,
        excavation_area_assumed: true,
        excavation_volume_m3: null,
        high_risk_area_m2: 0,
        excavation_in_high_risk_m2: { min: 0, max: 0 },
      },
    });
    const box = boxOf("개발 조건에 따른 영향");

    expect(box).toHaveTextContent("입력한 조건과 도형의 면적만 비교한 가정 기반 계산입니다.");
    expect(box).toHaveTextContent("분석한 육지 전체를 굴착한다고 가정");
    expect(box).toHaveTextContent("‘높음’ 이상 구간이 없습니다.");
    expect(box).not.toHaveTextContent("굴착 예상 부피");
    expect(box).not.toHaveTextContent("배치를 조정하면");
  });

  it("‘높음’ 이상과 겹치는 범위를 최소–최대로 보인다", async () => {
    await analyzeSeeded();
    const box = boxOf("개발 조건에 따른 영향");

    expect(box).toHaveTextContent("겹쳐 굴착될 수 있는 범위0㎡–15,000㎡");
    expect(box).toHaveTextContent("굴착 예상 부피120,000㎥");
    expect(box).toHaveTextContent("배치를 조정하면 ‘높음’ 이상 구간을 피할 수 있습니다(면적만 비교).");
  });

  it("확인할 사항은 상태를 글자로 알리고 법령 링크와 확인일을 둔다", async () => {
    await analyzeSeeded();
    const box = boxOf("확인할 사항");

    expect(box).toHaveTextContent("해당할 수 있음");
    expect(box).toHaveTextContent("지금 자료로는 해당하지 않음");
    expect(box).toHaveTextContent("확인 필요");
    expect(box).toHaveTextContent("법령 확인일 2026. 12. 20.");
    const link = within(box).getAllByRole("link", { name: "시험용 법령 조항" })[0]!;
    expect(link).toHaveAttribute("href", "https://example.org/law");
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("자료 이름과 출처 표기를 분석 정보에서 가져온다. 모르는 자료와 정보 없음도 알린다", async () => {
    await analyzeSeeded({ source_ids: ["test_dem", "new_source"] });

    expect(boxOf("한계와 출처")).toHaveTextContent("시험용 표고");
    expect(boxOf("한계와 출처")).toHaveTextContent("시험용 출처 표기");
    expect(boxOf("한계와 출처")).toHaveTextContent("이름을 알 수 없는 자료 (new_source)");
  });

  it("분석 정보가 없어도 결과를 보인다", async () => {
    await analyzeSeeded({}, { meta: null });

    expect(boxOf("한계와 출처")).toHaveTextContent("자료 이름과 출처 표기를 불러오지 못했습니다.");
    expect(within(results()).getByText("시험용 권고 문장입니다.")).toBeVisible();
  });
});

describe("개발 구역 패널: 분석을 마치면 결과의 첫머리가 보이게", () => {
  /** 패널의 스크롤 영역은 높이 600px. jsdom은 배치를 하지 않아 결과의 위치를 직접 준다. */
  function layout(resultTop: number) {
    const scroller = screen.getByTestId("scroller");
    const scrollTo = vi.fn();
    scroller.scrollTo = scrollTo as unknown as typeof scroller.scrollTo;
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      const top = this === scroller ? 0 : this.getAttribute("aria-label") === "분석 결과" ? resultTop : 0;
      return { top, bottom: top + 600 } as DOMRect;
    });
    return scrollTo;
  }

  function renderScrolling(hidden = false) {
    return render(
      <ZonePanel meta={makeMeta()} onShowOnMap={vi.fn()} onOpenCell={vi.fn()} getMapCenter={() => null} />,
      {
        wrapper: ({ children }) => (
          <div hidden={hidden}>
            <div data-testid="scroller" style={{ overflowY: "auto" }}>
              {children}
            </div>
          </div>
        ),
      },
    );
  }

  async function analyzeWith(resultTop: number, options: { width?: number; reducedMotion?: boolean } = {}) {
    installMatchMedia(options.width ?? 1440, { reducedMotion: options.reducedMotion ?? false });
    seedZone();
    renderScrolling();
    const scrollTo = layout(resultTop);
    const user = userEvent.setup();
    await user.click(analyzeButton());
    await screen.findByRole("region", { name: "분석 결과" });
    return scrollTo;
  }

  it.each([
    ["아래에 가려져 있으면", 900],
    ["첫 줄이 다 보이지 않으면", 580],
    ["위로 지나가 있으면", -300],
  ])("결과의 첫머리가 %s 그 자리로 부드럽게 옮기고 초점은 두지 않는다", async (_, top) => {
    const scrollTo = await analyzeWith(top);

    expect(scrollTo).toHaveBeenCalledExactlyOnceWith({ top, behavior: "smooth" });
    expect(analyzeButton()).toHaveFocus();
    expect(screen.getByText("분석 결과가 나왔습니다.")).toBeInTheDocument();
  });

  it("이미 보이면 옮기지 않는다", async () => {
    const scrollTo = await analyzeWith(400);

    expect(scrollTo).not.toHaveBeenCalled();
  });

  it("움직임 줄이기를 켰으면 바로 옮긴다(휴대전화 폭)", async () => {
    const scrollTo = await analyzeWith(900, { width: 390, reducedMotion: true });

    expect(scrollTo).toHaveBeenCalledExactlyOnceWith({ top: 900, behavior: "auto" });
  });

  it("실패하거나 취소하면 옮기지 않는다", async () => {
    installMatchMedia(1440);
    const failed = deferred<ZoneAnalysis>();
    const cancelled = deferred<ZoneAnalysis>();
    analyze.mockReturnValueOnce(failed.promise).mockReturnValueOnce(cancelled.promise);
    seedZone();
    renderScrolling();
    const scrollTo = layout(900);
    const user = userEvent.setup();

    await user.click(analyzeButton());
    failed.reject(new ApiError("network", "서버에 연결하지 못했습니다."));
    await screen.findByRole("alert");
    await user.click(analyzeButton());
    await act(async () => {
      state().cancelAnalysis();
      cancelled.resolve(makeZoneAnalysis());
    });

    expect(scrollTo).not.toHaveBeenCalled();
    expect(queryResults()).not.toBeInTheDocument();
  });

  it("패널이 닫혀 있으면 옮기지 않는다", async () => {
    installMatchMedia(1440);
    const call = deferred<ZoneAnalysis>();
    analyze.mockReturnValue(call.promise);
    const id = seedZone();
    renderScrolling(true);
    const scrollTo = layout(900);

    await act(async () => {
      const done = state().analyze(id);
      call.resolve(makeZoneAnalysis());
      await done;
    });

    expect(scrollTo).not.toHaveBeenCalled();
  });
});

describe("개발 구역 패널: 언어를 바꿀 때", () => {
  // 언어를 되돌릴 때 다시 받지 않도록 화면과 구역을 먼저 비운다.
  afterEach(() => {
    cleanup();
    state().reset();
    setLanguage("ko");
  });

  const KOREAN = "시험용 권고 문장입니다.";
  const ENGLISH = "Consult before design.";

  const translated = (analysisId?: string) => {
    const base = makeZoneAnalysis();
    return makeZoneAnalysis({
      recommendation: { key: "consult_first", text: ENGLISH, notes: [] },
      ...(analysisId === undefined ? {} : { analysis: { ...base.analysis, analysis_id: analysisId } }),
    });
  };

  it("분석 결과의 서버 문장을 새 언어로 다시 받아 바꾼다", async () => {
    await analyzeSeeded();
    analyze.mockResolvedValue(translated());

    await act(async () => setLanguage("en"));

    expect(screen.getByText(ENGLISH)).toBeInTheDocument();
    expect(screen.queryByText(KOREAN)).not.toBeInTheDocument();
  });

  it("분석 ID가 다른 응답이 오면 앞의 결과를 한국어 문장 그대로 두고 lang을 붙인다", async () => {
    await analyzeSeeded();
    analyze.mockResolvedValue(translated("R2-1111111111"));

    await act(async () => setLanguage("en"));

    expect(analyze).toHaveBeenCalledTimes(2);
    expect(screen.getByText(KOREAN)).toHaveAttribute("lang", "ko");
    expect(screen.queryByText(ENGLISH)).not.toBeInTheDocument();
    // 막대와 표의 등급 이름(서버의 한국어)도 lang="ko" 안에 둔다.
    const labels = screen.getAllByText("매우 낮음");
    expect(labels.length).toBeGreaterThan(0);
    for (const label of labels) expect(label.closest("[lang]")).toHaveAttribute("lang", "ko");
  });
});
