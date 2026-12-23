import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { PolygonGeometry, ZoneAnalysis } from "@/lib/api";
import { ResultDetails } from "@/components/zone/result-details";
import { ResultSummary } from "@/components/zone/result-summary";
import { installDialogStub } from "@/lib/compare/testing";
import type { ConditionField, ConditionForm } from "@/lib/zone/conditions";
import { buildZoneRequest } from "@/lib/zone/request";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE } from "@/lib/zone/testing";
import { makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { installMatchMedia } from "@/test-utils/match-media";
import { CompareZones } from "./compare-zones";

const state = () => useZoneStore.getState();

beforeAll(installDialogStub);

beforeEach(() => {
  state().reset();
  window.localStorage.clear();
  installMatchMedia(1440);
});

function seed(name: string, geometry: PolygonGeometry = SQUARE, form: Partial<ConditionForm> = {}): string {
  state().load(window.localStorage);
  const id = state().addZone(geometry)!;
  state().renameZone(id, name);
  for (const [field, value] of Object.entries({ developmentType: "housing", ...form })) {
    state().setCondition(id, field as ConditionField, value as never);
  }
  return id;
}

/** 지금 값으로 분석한 것처럼 결과를 넣는다. */
function analyzed(id: string, overrides: Partial<ZoneAnalysis> = {}): ZoneAnalysis {
  const zone = state().zones.find((item) => item.id === id)!;
  const built = buildZoneRequest(zone);
  if (!built.ok) throw new Error("시험용 구역의 조건이 올바르지 않습니다.");
  const analysis = makeZoneAnalysis(overrides);
  useZoneStore.setState((previous) => ({
    results: { ...previous.results, [id]: { request: built.request, analysis } },
  }));
  return analysis;
}

function seedAnalyzed(name: string, overrides: Partial<ZoneAnalysis> = {}): string {
  const id = seed(name);
  analyzed(id, overrides);
  return id;
}

const openButton = () => screen.getByRole("button", { name: "구역 비교" });
const dialog = () => screen.getByRole("dialog", { name: "구역 비교" });
const queryDialog = () => screen.queryByRole("dialog");
const table = () => within(dialog()).getByRole("table");
const choice = (name: string) => within(dialog()).getByRole("checkbox", { name });
const columnNames = () => within(table()).getAllByRole("columnheader").map((cell) => cell.textContent);
const needTwo = "분석한 구역이 둘 이상이면 비교할 수 있습니다";

async function openDialog() {
  const view = render(<CompareZones />);
  const user = userEvent.setup();
  await user.click(openButton());
  return { ...view, user };
}

describe("구역 비교 버튼", () => {
  it("분석한 구역이 둘이 안 되면 누를 수 없고 이유를 버튼에 이어 적는다", () => {
    seedAnalyzed("첫째");
    const second = seed("둘째", OTHER_SQUARE);
    render(<CompareZones />);

    expect(openButton()).toBeDisabled();
    expect(openButton()).toHaveAccessibleDescription(needTwo);
    expect(screen.getByText(needTwo)).toBeVisible();

    act(() => {
      analyzed(second);
    });

    expect(openButton()).toBeEnabled();
    expect(openButton()).not.toHaveAccessibleDescription();
    expect(screen.queryByText(needTwo)).not.toBeInTheDocument();
  });

  it("값이 바뀐 결과는 세지 않는다", () => {
    seedAnalyzed("첫째");
    const second = seedAnalyzed("둘째");
    render(<CompareZones />);
    expect(openButton()).toBeEnabled();

    act(() => state().setCondition(second, "developmentType", "road"));

    expect(openButton()).toBeDisabled();
  });

  it("열면 대화상자의 제목으로 초점을 옮기고, 닫으면 버튼으로 돌아온다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    const before = state();
    const { user } = await openDialog();

    expect(within(dialog()).getByRole("heading", { level: 2, name: "구역 비교" })).toHaveFocus();

    await user.click(within(dialog()).getByRole("button", { name: "닫기" }));

    expect(queryDialog()).not.toBeInTheDocument();
    expect(openButton()).toHaveFocus();
    // 지도와 구역 상태는 바뀌지 않는다.
    expect(state().zones).toBe(before.zones);
    expect(state().results).toBe(before.results);
    expect(state().selectedId).toBe(before.selectedId);
  });

  it("대화상자의 Esc는 바깥(패널 닫기)에 넘기지 않고, 브라우저의 닫기는 막지 않는다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    const outer = vi.fn();
    render(
      <div onKeyDown={outer}>
        <CompareZones />
      </div>,
    );
    await userEvent.setup().click(openButton());
    const title = within(dialog()).getByRole("heading", { level: 2 });

    const notPrevented = fireEvent.keyDown(title, { key: "Escape" });

    expect(notPrevented).toBe(true);
    expect(outer).not.toHaveBeenCalled();
    fireEvent.keyDown(title, { key: "a" });
    expect(outer).toHaveBeenCalledTimes(1);
  });

  it("브라우저가 닫아도(Esc) 초점이 버튼으로 돌아온다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    await openDialog();

    act(() => (dialog() as HTMLDialogElement).close());

    expect(queryDialog()).not.toBeInTheDocument();
    expect(openButton()).toHaveFocus();
  });
});

describe("비교표", () => {
  it("구역 이름을 열 머리글로, 항목을 행 머리글로 하는 표다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    await openDialog();

    expect(within(table()).getByText("분석한 구역 비교: 첫째, 둘째")).toBeInTheDocument();
    expect(columnNames()).toEqual(["첫째", "둘째"]);
    for (const header of within(table()).getAllByRole("columnheader")) expect(header).toHaveAttribute("scope", "col");

    const area = within(table()).getByRole("rowheader", { name: "면적" });
    expect(area).toHaveAttribute("scope", "row");
    expect(within(area.closest("tr")!).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
      "52,340㎡",
      "52,340㎡",
    ]);
  });

  it("묶음마다 이름을 적고, 세 지표를 따로 보인다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    await openDialog();

    const groups = [...table().querySelectorAll('th[scope="rowgroup"] > span:first-child')];
    expect(groups.map((item) => item.textContent)).toEqual([
      "구역",
      "위험도",
      "데이터 신뢰도",
      "예측 불확실성",
      "지정유산",
      "개발 영향",
      "확인할 사항",
      "조사 우선순위 의견",
    ]);
    // 등급 막대의 이름은 눈에는 감추지만 화면 낭독기의 목록 이름이 된다.
    expect(within(table()).getByRole("list", { name: "첫째 위험도 등급별 면적 비율" })).toBeInTheDocument();
    expect(within(table()).getByRole("list", { name: "둘째 예측 불확실성 등급별 면적 비율" })).toBeInTheDocument();
  });

  it("값이 크고 작은 것을 강조하거나 순위를 매기지 않고, 뜻이 아닌 것을 적는다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째", { inside: { ...makeZoneAnalysis().inside, risk: { ...makeZoneAnalysis().inside.risk, mean: 99 } } });
    await openDialog();

    expect(columnNames()).toEqual(["첫째", "둘째"]);
    expect(dialog()).not.toHaveTextContent(/추천|우승|더 안전|더 적합|1위|총점|점수 합/);
    expect(
      within(dialog()).getByText(
        "숫자를 나란히 놓은 것이며 어느 구역이 개발에 더 알맞다는 뜻이 아닙니다. 위험도가 낮아도 유적이 없다는 뜻이 아닙니다.",
      ),
    ).toBeVisible();
    expect(within(dialog()).getByText("분석 ID R1-0000000000 · 분석한 날짜 2026. 12. 26.")).toBeVisible();
    expect(within(dialog()).getByText("시뮬레이션 데이터")).toBeVisible();
  });

  it("조건이 다르면 표 위에 알린다", async () => {
    seedAnalyzed("첫째");
    const second = seed("둘째", OTHER_SQUARE, { developmentType: "road" });
    analyzed(second, {
      impact: { ...makeZoneAnalysis().impact, conditions: { ...makeZoneAnalysis().impact.conditions, development_type: "road" } },
    });
    await openDialog();

    const note = within(dialog()).getByRole("note");
    expect(note).toHaveTextContent("주변 거리나 개발 조건이 서로 다릅니다.");
    expect(note.compareDocumentPosition(table()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("결과 화면과 글자까지 같은 값을 보인다", async () => {
    const overrides: Partial<ZoneAnalysis> = { impact: { ...makeZoneAnalysis().impact, excavation_area_assumed: true } };
    seedAnalyzed("첫째", overrides);
    seedAnalyzed("둘째", overrides);
    const analysis = makeZoneAnalysis(overrides);
    const screenOfResult = render(
      <section aria-label="결과 화면">
        <ResultSummary analysis={analysis} />
        <ResultDetails analysis={analysis} meta={makeMeta()} onOpenCell={() => undefined} />
      </section>,
    );
    const resultView = screen.getByRole("region", { name: "결과 화면" });
    const result = resultView.textContent!;
    screenOfResult.unmount();
    await openDialog();

    const cellsOf = (label: string, group: string) => {
      const groupRow = [...table().querySelectorAll('th[scope="rowgroup"]')].find((cell) =>
        cell.textContent!.startsWith(group),
      )!;
      const rows = [...groupRow.closest("tbody")!.querySelectorAll("tr")];
      const row = rows.find((item) => item.querySelector('th[scope="row"]')?.textContent === label)!;
      // 등급 막대의 이름(id가 있는 p)은 비교 화면에만 있다.
      return [...row.querySelectorAll("td")].map((cell) =>
        [...cell.querySelectorAll("li, p:not([id])")].map((line) => line.textContent!),
      );
    };
    const same = (group: string, labels: string[]) => {
      for (const label of labels) {
        const lines = cellsOf(label, group).flat();
        // 칸을 못 찾아 아무것도 견주지 않고 지나가지 않게 한다.
        expect(lines.length, `${group} ${label}`).toBeGreaterThan(1);
        for (const line of lines) expect(result, `${group} ${label}`).toContain(line);
      }
    };

    same("구역", ["면적", "개발 유형"]);
    same("위험도", ["등급별 면적 비율", "평균", "최고"]);
    same("데이터 신뢰도", ["등급별 면적 비율", "평균", "가장 낮은 값"]);
    same("예측 불확실성", ["등급별 면적 비율", "평균", "가장 높은 값"]);
    same("지정유산", ["가장 가까운 유산까지 거리"]);
    same("개발 영향", ["굴착 예상 면적", "‘높음’ 이상 구간", "겹쳐 굴착될 수 있는 범위"]);
    same("확인할 사항", ["해당할 수 있음", "지금 자료로는 해당하지 않음", "확인 필요"]);
    same("조사 우선순위 의견", ["의견"]);
    // 유형별 값과 유산 이름은 결과 화면에서는 따로 적혀 있다.
    for (const [value] of cellsOf("고분·묘 위험도", "위험도")) {
      const [, mean, max] = /^평균 (.+) · 최고 (.+)$/.exec(value!)!;
      expect(result).toContain(`고분·묘${mean}${max}`);
    }
    expect(cellsOf("겹치는 지정·보호구역", "지정유산")[0]).toEqual(["1개", "시험용 유산 1(지정구역)"]);
    expect(result).toContain("시험용 유산 1");
    expect(result).toContain("지정구역");
  });
});

describe("비교할 구역 고르기", () => {
  it("처음에는 결과가 있는 앞의 셋을 고르고, 나머지는 '3개까지'라고 적어 고를 수 없게 한다", async () => {
    seedAnalyzed("하나");
    seed("둘(분석 전)");
    seedAnalyzed("셋");
    seedAnalyzed("넷");
    seedAnalyzed("다섯");
    const { user } = await openDialog();

    expect(["하나", "셋", "넷"].map((name) => (choice(name) as HTMLInputElement).checked)).toEqual([true, true, true]);
    expect(choice("다섯")).not.toBeChecked();
    expect(choice("다섯")).toBeDisabled();
    expect(choice("다섯")).toHaveAccessibleDescription("3개까지");
    expect(columnNames()).toEqual(["하나", "셋", "넷"]);

    await user.click(choice("셋"));
    expect(choice("다섯")).toBeEnabled();
    expect(choice("다섯")).not.toHaveAccessibleDescription();

    await user.click(choice("다섯"));
    expect(columnNames()).toEqual(["하나", "넷", "다섯"]);
    expect(choice("셋")).toBeDisabled();
  });

  it("하나만 남으면 표 대신 하나 더 고르라고 알리고, 모두 빼면 둘 이상 고르라고 한다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    const { user } = await openDialog();

    await user.click(choice("둘째"));

    expect(within(dialog()).getByRole("status")).toHaveTextContent("비교할 구역을 하나 더 고르세요");
    expect(within(dialog()).queryByRole("table")).not.toBeInTheDocument();

    await user.click(choice("첫째"));
    expect(within(dialog()).getByRole("status")).toHaveTextContent("비교할 구역을 둘 이상 고르세요");

    await user.click(choice("첫째"));
    await user.click(choice("둘째"));
    expect(within(dialog()).getByRole("status")).toBeEmptyDOMElement();
    expect(columnNames()).toEqual(["첫째", "둘째"]);
  });

  it("결과가 없거나 값이 바뀐 구역은 이유를 적고 고를 수 없게 한다", async () => {
    seed("분석 전");
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    const changed = seedAnalyzed("바뀜");
    state().setCondition(changed, "buffer", "300");
    await openDialog();

    expect(choice("분석 전")).toBeDisabled();
    expect(choice("분석 전")).toHaveAccessibleDescription("아직 분석하지 않음");
    expect(choice("바뀜")).toBeDisabled();
    expect(choice("바뀜")).toHaveAccessibleDescription("값이 바뀌어 다시 분석해야 함");
    expect(columnNames()).toEqual(["첫째", "둘째"]);
  });

  it("가장 최근 분석과 ID가 다른 구역은 다시 분석하라고 적고 고를 수 없게 한다", async () => {
    const base = makeZoneAnalysis();
    seedAnalyzed("옛 분석", {
      analysis: { ...base.analysis, analysis_id: "R1-1111111111" },
      analyzed_at: "2026-12-25T03:00:00Z",
    });
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    await openDialog();

    expect(choice("옛 분석")).toBeDisabled();
    expect(choice("옛 분석")).toHaveAccessibleDescription("다른 분석 결과로 계산함. 다시 분석하세요.");
    expect(columnNames()).toEqual(["첫째", "둘째"]);
  });

  it("이름이 같은 구역은 목록 순서를 붙여, 체크 상자와 열 머리글이 같다", async () => {
    seedAnalyzed("창고 부지");
    seedAnalyzed("창고 부지");
    await openDialog();

    expect(choice("창고 부지 (목록 1번째)")).toBeChecked();
    expect(choice("창고 부지 (목록 2번째)")).toBeChecked();
    expect(columnNames()).toEqual(["창고 부지 (목록 1번째)", "창고 부지 (목록 2번째)"]);
  });

  it("열 때마다 처음 고른 값으로 시작한다", async () => {
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    const { user } = await openDialog();
    await user.click(choice("둘째"));
    await user.click(within(dialog()).getByRole("button", { name: "닫기" }));

    await user.click(openButton());

    expect(choice("둘째")).toBeChecked();
    expect(columnNames()).toEqual(["첫째", "둘째"]);
  });

  it("열려 있는 동안 고른 구역이 고를 수 없게 되면 빠진다", async () => {
    seedAnalyzed("첫째");
    const second = seedAnalyzed("둘째");
    seedAnalyzed("셋째");
    await openDialog();
    expect(columnNames()).toEqual(["첫째", "둘째", "셋째"]);

    act(() => state().setCondition(second, "developmentType", "road"));

    expect(columnNames()).toEqual(["첫째", "셋째"]);
    expect(choice("둘째")).toBeDisabled();
    expect(choice("둘째")).not.toBeChecked();
  });
});

describe("좁은 화면(640px 미만)", () => {
  it("표 없이 항목마다 구역 이름과 값을 세로로 쌓는다", async () => {
    installMatchMedia(360);
    seedAnalyzed("창고 부지");
    seedAnalyzed("창고 부지");
    await openDialog();

    expect(within(dialog()).queryByRole("table")).not.toBeInTheDocument();
    expect(within(dialog()).getAllByRole("heading", { level: 3 }).map((item) => item.textContent)).toEqual([
      "구역",
      "위험도",
      "데이터 신뢰도",
      "예측 불확실성",
      "지정유산",
      "개발 영향",
      "확인할 사항",
      "조사 우선순위 의견",
    ]);
    const area = within(dialog()).getByRole("heading", { level: 4, name: "면적" }).parentElement!;
    const terms = [...area.querySelectorAll("dt")].map((item) => item.textContent);
    expect(terms).toEqual(["창고 부지 (목록 1번째)", "창고 부지 (목록 2번째)"]);
    expect([...area.querySelectorAll("dd")].map((item) => item.textContent)).toEqual(["52,340㎡", "52,340㎡"]);
    expect(within(dialog()).getByText(/^숫자를 나란히 놓은 것이며/)).toBeVisible();
  });

  it("화면 폭이 바뀌면 같은 내용을 다른 구조로 보인다", async () => {
    const media = installMatchMedia(800);
    seedAnalyzed("첫째");
    seedAnalyzed("둘째");
    await openDialog();
    const wide = within(table()).getAllByRole("rowheader").length;

    act(() => media.setWidth(639));

    expect(within(dialog()).queryByRole("table")).not.toBeInTheDocument();
    // 표의 묶음 머리글(8개)을 뺀 행 머리글이 좁은 화면의 항목 이름(h4)이 된다.
    expect(within(dialog()).getAllByRole("heading", { level: 4 })).toHaveLength(wide - 8);

    act(() => media.setWidth(640));
    expect(within(dialog()).getByRole("table")).toBeInTheDocument();
  });
});
