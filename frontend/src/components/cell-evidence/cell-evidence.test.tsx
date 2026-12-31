import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { CellEvidence } from "@/components/cell-evidence/cell-evidence";
import type { CellDetail, CellType, Factor, Meta } from "@/lib/api";
import { initialEvidenceOpenState, useEvidenceOpenStore } from "@/lib/cell-evidence/open-state";
import { makeCell, makeMeta } from "@/test-utils/api-fixtures";

beforeEach(() => {
  useEvidenceOpenStore.setState(initialEvidenceOpenState);
});

const SECTIONS = ["유형별 결과와 근거", "신뢰도에서 감점된 이유", "지형 값", "계산에 쓰지 못한 자료", "한계와 출처"];
const TYPE_NAMES = ["생활·생산·기타", "불교유산", "성곽·관아", "고분·묘"];

function renderEvidence(cell: CellDetail = makeCell(), meta: Meta = makeMeta()) {
  return { user: userEvent.setup(), ...render(<CellEvidence cell={cell} meta={meta} />) };
}

/** 접는 항목의 버튼. 뒤에 붙는 요약(개수)은 이름에 들어가므로 앞부분만 맞춘다. */
const sectionButton = (title: string) => screen.getByRole("button", { name: new RegExp(`^${title}`) });
const typeButton = (name: string) => screen.getByRole("button", { name: `${name} 근거 보기` });

/** 접는 항목의 내용. 접혀 있으면 `hidden`이라 화면 낭독기 조회에는 잡히지 않는다. */
const contentOf = (button: HTMLElement) => document.getElementById(button.getAttribute("aria-controls") ?? "") as HTMLElement;

const openSection = async (user: ReturnType<typeof userEvent.setup>, title: string) => {
  await user.click(sectionButton(title));
  return contentOf(sectionButton(title));
};

const warned = (overrides: Partial<CellDetail> = {}) =>
  makeCell({ warnings: [{ code: "far_from_known_sites", message: "3km 안에 지정유산이 없습니다." }], ...overrides });

function withFactors(change: (factor: Factor, index: number) => Factor): CellDetail {
  const cell = makeCell();
  const types = cell.types.map((type): CellType => ({
    ...type,
    components: type.components.map((component) =>
      component.key === "environment" ? { ...component, factors: component.factors.map(change) } : component,
    ),
  }));
  return { ...cell, types };
}

describe("근거 화면의 구성", () => {
  it("'점수의 근거' 아래에 다섯 항목을 지시한 순서대로 두고 첫 항목만 펼친다", () => {
    renderEvidence();

    expect(screen.getByRole("heading", { level: 3, name: "점수의 근거" })).toBeInTheDocument();
    // 제목이 접는 버튼을 감싸므로 요약(개수)까지 제목의 이름이 된다. 제목은 항목마다 하나다.
    const headings = screen.getAllByRole("heading", { level: 4 });
    expect(headings.map((node) => node.textContent?.trim())).toEqual([
      "유형별 결과와 근거",
      "신뢰도에서 감점된 이유 감점 5개",
      "지형 값",
      "계산에 쓰지 못한 자료 2가지",
      "한계와 출처",
    ]);
    expect(headings.map((node) => within(node).getByRole("button"))).toEqual(SECTIONS.map(sectionButton));
    expect(SECTIONS.map((title) => sectionButton(title).getAttribute("aria-expanded"))).toEqual([
      "true",
      "false",
      "false",
      "false",
      "false",
    ]);
  });

  it("항목마다 위에 구분선이 남는다(항목을 다시 감싸면 `first:border-t-0`이 선을 지운다)", () => {
    renderEvidence();

    for (const button of SECTIONS.map(sectionButton)) {
      const item = button.closest("h4")?.parentElement;
      expect(item).toHaveClass("border-t");
      expect(item?.previousElementSibling).not.toBeNull();
    }
  });

  it("제목 단계를 건너뛰지 않는다(h3 → h4 → h5)", async () => {
    const { user } = renderEvidence();
    for (const title of SECTIONS.slice(1)) await user.click(sectionButton(title));
    for (const name of TYPE_NAMES) await user.click(typeButton(name));

    const levels = screen.getAllByRole("heading").map((node) => Number(node.tagName.slice(1)));
    expect(levels[0]).toBe(3);
    levels.reduce((previous, level) => {
      expect(level).toBeLessThanOrEqual(previous + 1);
      return level;
    }, 3);
    expect(Math.max(...levels)).toBe(5);
  });

  it("요약에서 이미 보이는 값(지표 요약, 겹치는 유산)은 되풀이하지 않는다", async () => {
    const { container, user } = renderEvidence();
    for (const title of SECTIONS.slice(1)) await user.click(sectionButton(title));

    const text = container.textContent ?? "";
    expect(text).not.toContain("시험용 유산 1");
    expect(text).not.toContain("예측 불확실성");
    expect(text).not.toMatch(/유적 있음|안전|위험 지역|확률|정확도/);
  });
});

describe("유형별 결과와 근거", () => {
  it("유형 목록 위에 종합 위험도를 만드는 방법을 한 문장으로 적는다", () => {
    renderEvidence();

    const content = contentOf(sectionButton("유형별 결과와 근거"));
    const sentence = within(content).getByText(
      "종합 위험도는 네 유형의 점수를 유산 수에 따라 가중 평균한 뒤 경주시 안의 순위로 바꾼 값입니다.",
    );
    const list = within(content).getByRole("list", { name: "유산 유형별 점수" });
    expect(sentence.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("네 유형을 응답 순서대로 점수와 등급 이름과 함께 보이고, 접혀 있어도 보인다", () => {
    renderEvidence();

    const items = within(screen.getByRole("list", { name: "유산 유형별 점수" })).getAllByRole("listitem");
    expect(items).toHaveLength(4);
    expect(items.map((item) => item.textContent)).toEqual([
      expect.stringContaining("생활·생산·기타"),
      expect.stringContaining("불교유산"),
      expect.stringContaining("성곽·관아"),
      expect.stringContaining("고분·묘"),
    ]);
    expect(items[0]).toHaveTextContent("91.0");
    expect(items[0]).toHaveTextContent("높음");
    expect(items[2]).toHaveTextContent("50.0");
    expect(items[2]).toHaveTextContent("낮음");
    expect(TYPE_NAMES.map((name) => typeButton(name).getAttribute("aria-expanded"))).toEqual([
      "false",
      "false",
      "false",
      "false",
    ]);
  });

  it("유형을 펼치면 쓴 요소와 점수, 그리고 평균했다는 설명이 나온다", async () => {
    const { user } = renderEvidence();

    await user.click(typeButton("생활·생산·기타"));
    const content = contentOf(typeButton("생활·생산·기타"));

    expect(within(content).getByText("환경 유사도, 근접도, 입지 규칙을 같은 비중으로 평균한 뒤 경주시 안의 순위로 바꾼 값입니다.")).toBeVisible();
    for (const [name, score] of [["환경 유사도", "78.1"], ["근접도", "99.0"], ["입지 규칙", "88.0"]]) {
      expect(within(content).getByText(name ?? "")).toBeVisible();
      expect(within(content).getByText(score ?? "")).toBeVisible();
    }
  });

  it("요소가 둘이면 둘만 적는다", async () => {
    const { user } = renderEvidence();

    await user.click(typeButton("불교유산"));

    expect(contentOf(typeButton("불교유산"))).toHaveTextContent("환경 유사도, 근접도를 같은 비중으로 평균한 뒤");
    expect(contentOf(typeButton("불교유산"))).not.toHaveTextContent("입지 규칙");
  });

  it("표본이 적은 유형은 거리만으로 계산한 이유를 적는다", async () => {
    const { user } = renderEvidence();

    await user.click(typeButton("성곽·관아"));
    const content = contentOf(typeButton("성곽·관아"));

    expect(content).toHaveTextContent("지정유산이 8건뿐이라 거리만으로 계산했습니다.");
    expect(content).not.toHaveTextContent("같은 비중");
    expect(content).not.toHaveTextContent("환경 유사도,");
  });

  it("환경 유사도는 요인마다 값, 구간, 두 비율과 비교 결과를 적고 막대 둘을 같은 눈금으로 그린다", async () => {
    const { user } = renderEvidence();

    await user.click(typeButton("불교유산"));
    const content = contentOf(typeButton("불교유산"));

    const factors = within(content).getAllByRole("listitem");
    expect(factors).toHaveLength(4);
    const elevation = factors[0] as HTMLElement;
    expect(elevation).toHaveTextContent("표고");
    expect(elevation).toHaveTextContent("44m");
    expect(elevation).toHaveTextContent("이 유형 유산의 31.0%, 시 면적의 12.4%가 같은 구간(50m 미만)에 있습니다.");
    expect(elevation).toHaveTextContent("유산이 상대적으로 많은 조건");

    const [siteBar, areaBar] = [...elevation.querySelectorAll<HTMLElement>("[data-share-bar]")];
    expect(siteBar?.style.width).toBe("31%");
    expect(areaBar?.style.width).toBe("12.4%");
    expect(siteBar?.closest("[aria-hidden='true']")).not.toBeNull();

    expect(factors[1]).toHaveTextContent("구간(3° 이상 6° 미만)");
    expect(factors[2]).toHaveTextContent("구간(150m 이상)");
    expect(factors[2]).toHaveTextContent("유산이 상대적으로 적은 조건");
    expect(factors[3]).toHaveTextContent("구간(100m 이상 200m 미만)");
  });

  it("비율이 null이면 문장과 막대를 그리지 않고 구간과 '비교할 자료가 없습니다'를 적는다", async () => {
    const cell = withFactors((factor, index) => (index === 0 ? { ...factor, site_percent: null } : factor));
    const { user } = renderEvidence(cell);

    await user.click(typeButton("불교유산"));
    const elevation = within(contentOf(typeButton("불교유산"))).getAllByRole("listitem")[0] as HTMLElement;

    expect(elevation).toHaveTextContent("비교할 자료가 없습니다.");
    expect(elevation).toHaveTextContent("구간 50m 미만");
    expect(elevation).not.toHaveTextContent("이 유형 유산의");
    expect(elevation).not.toHaveTextContent("0.0%");
    expect(elevation.querySelector("[data-share-bar]")).toBeNull();
  });

  it("값이 구간의 위 끝과 같아 보이면 반올림 때문이라고 알리고 값은 고치지 않는다", async () => {
    const cell = withFactors((factor, index) =>
      index === 0 ? { ...factor, value: 50, range_max: 50 } : factor,
    );
    const { user } = renderEvidence(cell);

    await user.click(typeButton("불교유산"));
    const [elevation, slope] = within(contentOf(typeButton("불교유산"))).getAllByRole("listitem");

    expect(elevation).toHaveTextContent("50m");
    expect(elevation).toHaveTextContent("반올림한 값이라 구간의 끝과 같게 보입니다.");
    expect(slope).not.toHaveTextContent("반올림");
  });

  it("정수로 적으면 구간 끝에 닿는 값은 소수까지 적는다", async () => {
    const cell = withFactors((factor, index) => (index === 0 ? { ...factor, value: 49.6, range_max: 50 } : factor));
    const { user } = renderEvidence(cell);

    await user.click(typeButton("불교유산"));
    const elevation = within(contentOf(typeButton("불교유산"))).getAllByRole("listitem")[0] as HTMLElement;

    expect(elevation).toHaveTextContent("49.6m");
    expect(elevation).not.toHaveTextContent("반올림");
  });

  it("근접도는 거리를 적고, 0이면 구역과 겹친다고 적는다", async () => {
    const cell = makeCell();
    const types = cell.types.map((type) => ({
      ...type,
      components: type.components.map((component) =>
        component.key === "proximity" ? { ...component, nearest_site_m: type.key === "buddhist" ? 0 : 591 } : component,
      ),
    }));
    const { user } = renderEvidence({ ...cell, types });

    await user.click(typeButton("생활·생산·기타"));
    await user.click(typeButton("불교유산"));

    expect(contentOf(typeButton("생활·생산·기타"))).toHaveTextContent("같은 유형에서 가장 가까운 유산까지 591m");
    expect(contentOf(typeButton("불교유산"))).toHaveTextContent("이 격자가 같은 유형 유산의 구역과 겹칩니다.");
    expect(contentOf(typeButton("불교유산"))).not.toHaveTextContent("까지");
  });

  it("입지 규칙은 등급을 색 없이 적고 출처 링크와 한계를 함께 적는다", async () => {
    const { user } = renderEvidence();

    await user.click(typeButton("생활·생산·기타"));
    const content = contentOf(typeButton("생활·생산·기타"));

    expect(content).toHaveTextContent("5단계 가운데 4등급");
    expect(content).toHaveTextContent("5에 가까울수록 그 연구에서 유적이 많던 조건입니다.");
    expect(content).toHaveTextContent(
      "울산 선사 생활유적 연구의 규칙이며 신라 유산에 맞춘 것이 아닙니다. 지정유산으로는 효과를 확인하지 못했습니다.",
    );
    const link = within(content).getByRole("link", { name: "시험용 입지 규칙 출처" });
    expect(link).toHaveAttribute("href", "https://example.org/rule");
    expect(link).toHaveAttribute("target", "_blank");

    const rule = content.querySelector<HTMLElement>("[data-rule-grades]") as HTMLElement;
    expect(rule.querySelectorAll("[style]")).toHaveLength(0);
  });

  it("경고가 없으면 가까이에 알려진 유산이 없다는 말을 하지 않는다", async () => {
    const { container, user } = renderEvidence();
    for (const name of TYPE_NAMES) await user.click(typeButton(name));

    expect(container).not.toHaveTextContent("가까이에 알려진 유산이 없다는 이유로");
  });
});

describe("알려진 유산에서 먼 격자", () => {
  const lowered = "가까이에 알려진 유산이 없다는 이유로 낮아진 점수일 수 있습니다.";
  const note = `${lowered} 환경 유사도를 함께 보세요.`;

  /** 응답 순서를 바꾼 유형 목록. 성곽·관아는 환경 유사도를 쓰지 않는 유형이다. */
  const typesInOrder = (...keys: CellType["key"][]): CellType[] =>
    keys.map((key) => {
      const type = makeCell().types.find((item) => item.key === key);
      if (type === undefined) throw new Error(`시험 자료에 ${key} 유형이 없습니다.`);
      return type;
    });

  it("환경 유사도를 쓰는 첫 유형을 펼친 채로 보이고 근접도에 안내를 붙인다", () => {
    renderEvidence(warned());

    expect(typeButton("생활·생산·기타")).toHaveAttribute("aria-expanded", "true");
    expect(typeButton("불교유산")).toHaveAttribute("aria-expanded", "false");
    expect(contentOf(typeButton("생활·생산·기타"))).toHaveTextContent(note);
  });

  it("첫 번째 유형이 환경 유사도를 쓰지 않으면 건너뛰고, 쓰는 유형 가운데 첫 번째를 펼친다", () => {
    renderEvidence(warned({ types: typesInOrder("fortress", "buddhist", "living", "tomb") }));

    expect(
      ["성곽·관아", "불교유산", "생활·생산·기타", "고분·묘"].map((name) => typeButton(name).getAttribute("aria-expanded")),
    ).toEqual(["false", "true", "false", "false"]);
  });

  it("환경 유사도를 쓰는 유형이 하나도 없으면 아무 것도 저절로 펼치지 않는다", () => {
    const proximityOnly = makeCell().types.map((type): CellType => ({
      ...type,
      components: type.components.filter((component) => component.key === "proximity"),
    }));
    renderEvidence(warned({ types: proximityOnly }));

    for (const name of TYPE_NAMES) expect(typeButton(name)).toHaveAttribute("aria-expanded", "false");
  });

  it("환경 유사도를 쓰지 않는 유형에는 '환경 유사도를 함께 보세요'를 붙이지 않는다", async () => {
    const { user } = renderEvidence(warned());

    await user.click(typeButton("성곽·관아"));

    const fortress = contentOf(typeButton("성곽·관아"));
    expect(within(fortress).getByText(lowered)).toBeVisible();
    expect(fortress).not.toHaveTextContent("환경 유사도를 함께 보세요");
    expect(within(contentOf(typeButton("생활·생산·기타"))).getByText(note)).toBeVisible();
  });

  it("그 유형을 다른 격자에서 접었어도 먼 격자에서는 펼쳐 보인다", async () => {
    const { user, unmount } = renderEvidence();
    await user.click(typeButton("생활·생산·기타"));
    await user.click(typeButton("생활·생산·기타"));
    unmount();

    renderEvidence(warned());

    expect(typeButton("생활·생산·기타")).toHaveAttribute("aria-expanded", "true");
  });

  it("먼 격자에서 접으면 접힌 채로 있다", async () => {
    const { user, unmount } = renderEvidence(warned());
    await user.click(typeButton("생활·생산·기타"));
    expect(typeButton("생활·생산·기타")).toHaveAttribute("aria-expanded", "false");
    unmount();

    renderEvidence(warned({ cell_id: "100m_E1100000_N1700000" }));

    expect(typeButton("생활·생산·기타")).toHaveAttribute("aria-expanded", "false");
  });

  it("경고가 있다고 다른 격자의 펼침 상태가 바뀌지는 않는다", () => {
    const { unmount } = renderEvidence(warned());
    unmount();

    renderEvidence();

    expect(typeButton("생활·생산·기타")).toHaveAttribute("aria-expanded", "false");
  });
});

describe("펼침 상태 유지", () => {
  it("다른 격자를 골라도 펼친 항목과 유형이 남고, 내용은 바뀐다", async () => {
    const { user, unmount } = renderEvidence();
    await user.click(sectionButton("지형 값"));
    await user.click(typeButton("불교유산"));
    unmount();

    const other = makeCell({ cell_id: "100m_E1100000_N1700000" });
    renderEvidence({ ...other, terrain: [{ key: "elevation_m", name: "표고", value: 210, unit: "m", source_id: "test_dem" }] });

    expect(sectionButton("지형 값")).toHaveAttribute("aria-expanded", "true");
    expect(typeButton("불교유산")).toHaveAttribute("aria-expanded", "true");
    expect(contentOf(sectionButton("지형 값"))).toHaveTextContent("210m");
  });

  it("키보드만으로 펼치고 접는다", async () => {
    const { user } = renderEvidence();

    await user.tab();
    expect(sectionButton("유형별 결과와 근거")).toHaveFocus();
    await user.tab();
    expect(typeButton("생활·생산·기타")).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(typeButton("생활·생산·기타")).toHaveAttribute("aria-expanded", "true");
    await user.keyboard(" ");
    expect(typeButton("생활·생산·기타")).toHaveAttribute("aria-expanded", "false");
  });
});

describe("신뢰도에서 감점된 이유", () => {
  it("시 전체와 이 격자를 나눠 큰 감점부터 100점에서 빼 가며 지금 점수를 보인다", async () => {
    const { user } = renderEvidence();

    const content = await openSection(user, "신뢰도에서 감점된 이유");
    const table = within(content).getByRole("table");

    expect(within(table).getAllByRole("columnheader").map((node) => node.textContent)).toContain("남은 점수");
    const rows = within(table).getAllByRole("row").map((row) => row.textContent ?? "");
    const text = rows.join("|");
    // 감점 문구는 서버가 정하고 바뀔 수 있으므로, 글자가 아니라 key로 찾아 순서를 본다.
    const labelOf = (key: string): string => {
      const found = makeCell().confidence.deductions.find((item) => item.key === key);
      if (found === undefined) throw new Error(`시험 자료에 ${key} 감점이 없습니다.`);
      return found.label;
    };
    const order = [
      "시작", "시 전체에 해당", labelOf("survey_history"), labelOf("geology"), labelOf("history_map"),
      "이 격자에 해당", labelOf("built"), labelOf("tree"), "데이터 신뢰도",
    ];
    // 감점 이유는 행 머리글이라 숫자가 이유와 묶여 읽힌다.
    expect(within(table).getByRole("rowheader", { name: labelOf("geology") })).toBeInTheDocument();
    const positions = order.map((label) => text.indexOf(label));
    expect(positions.every((position) => position >= 0)).toBe(true);
    expect([...positions].sort((a, b) => a - b)).toEqual(positions);
    for (const remaining of ["100.0", "85.0", "75.0", "70.0", "67.0"]) expect(text).toContain(remaining);
    expect(rows.at(-1)).toContain("66.4");
    expect(content).toHaveTextContent("100점에서 아래 감점을 뺀 값이 데이터 신뢰도입니다.");
  });

  it("감점이 0인 항목은 '감점 없음'으로 작게 모아 적는다", async () => {
    const { user } = renderEvidence();

    const content = await openSection(user, "신뢰도에서 감점된 이유");

    expect(within(content).getByText("감점 없음")).toBeVisible();
    const none = within(content).getByRole("list", { name: "감점 없음" });
    expect(within(none).getByText("가까운 곳에 비교할 유산이 적다")).toBeVisible();
    expect(within(content).getByRole("table")).not.toHaveTextContent("가까운 곳에 비교할 유산이 적다");
  });

  it("지시서의 두 문장을 적는다", async () => {
    const { user } = renderEvidence();

    const content = await openSection(user, "신뢰도에서 감점된 이유");

    expect(content).toHaveTextContent("감점 폭은 측정값이 아니라 공개한 판단 규칙입니다.");
    expect(content).toHaveTextContent(
      "위험도와 신뢰도는 따로 계산하지만 둘 다 알려진 유산까지의 거리를 쓰기 때문에 함께 높아지는 경향이 있습니다.",
    );
  });

  it("감점의 합이 점수와 어긋나면 빼 가는 과정을 보이지 않고 그 이유를 적는다", async () => {
    const cell = makeCell();
    const { user } = renderEvidence({ ...cell, confidence: { ...cell.confidence, score: 70 } });

    const content = await openSection(user, "신뢰도에서 감점된 이유");

    expect(content).toHaveTextContent("감점의 합이 점수와 맞지 않아 빼 나가는 과정은 보이지 않습니다.");
    expect(within(content).getByRole("table")).not.toHaveTextContent("남은 점수");
    expect(content).not.toHaveTextContent("100점에서 아래 감점을 뺀 값");
    expect(content).not.toHaveTextContent("85.0");
    expect(content).toHaveTextContent("지표·발굴조사 이력 자료가 없다");
  });
});

describe("지형 값", () => {
  it("이름, 값과 단위, 원본 자료의 제목을 적는다", async () => {
    const { user } = renderEvidence();

    const content = await openSection(user, "지형 값");

    expect(content).toHaveTextContent("표고");
    expect(content).toHaveTextContent("44m");
    expect(content).toHaveTextContent("4.2°");
    expect(content).toHaveTextContent("시험용 표고");
    expect(content).toHaveTextContent("시험용 자료");
  });

  it("분석 정보에 없는 자료는 번호를 제목으로 적는다", async () => {
    const { user } = renderEvidence(
      makeCell({ terrain: [{ key: "elevation_m", name: "표고", value: 1, unit: "m", source_id: "lost_set" }] }),
    );

    expect(await openSection(user, "지형 값")).toHaveTextContent("lost_set");
  });
});

describe("계산에 쓰지 못한 자료", () => {
  it("이름을 나열하고 값을 추정해 채우지 않았다고 적는다", async () => {
    const { user } = renderEvidence();

    const content = await openSection(user, "계산에 쓰지 못한 자료");

    expect(within(content).getAllByRole("listitem").map((node) => node.textContent)).toEqual(["지질", "토양"]);
    expect(content).toHaveTextContent("값을 추정해 채우지 않았습니다.");
    expect(sectionButton("계산에 쓰지 못한 자료")).toHaveTextContent("2가지");
  });

  it("목록이 비어 있으면 빈 목록을 완전하다고 말하지 않는다", async () => {
    const { user } = renderEvidence(makeCell({ missing_inputs: [] }));

    const content = await openSection(user, "계산에 쓰지 못한 자료");

    expect(content).toHaveTextContent("계산에 쓰지 못한 자료로 따로 적힌 것이 없습니다.");
    expect(content).not.toHaveTextContent("값을 추정해");
  });
});

describe("한계와 출처", () => {
  it("한계 문장, 이 격자에 쓴 자료의 제목과 고지 문구 원문, 수집 날짜, 분석 정보를 적는다", async () => {
    const { user } = renderEvidence(makeCell({ limitations: ["서버가 준 한계 문장 그대로."] }));

    const content = await openSection(user, "한계와 출처");

    expect(content).toHaveTextContent("서버가 준 한계 문장 그대로.");
    expect(content).toHaveTextContent("시험용 표고");
    expect(content).toHaveTextContent("시험용 출처 표기");
    expect(content).toHaveTextContent("수집 2026. 12. 20.");
    expect(content).toHaveTextContent("표기할 출처 문구가 없습니다.");
    expect(content).toHaveTextContent("수집 기록 없음");
    expect(content).not.toHaveTextContent("받은 날짜");
    expect(content).toHaveTextContent("R1-0000000000");
    expect(content).toHaveTextContent("2026. 12. 20.");
    expect(content).toHaveTextContent("risk-1.0");
  });

  it("긴 자료 제목과 고지 문구도 빠짐없이 적는다", async () => {
    const title = `아주 긴 자료 제목 ${"가나다라마바사".repeat(20)}`;
    const attribution = `produced using ${"Copernicus-WorldDEM-30-".repeat(8)}`;
    const meta = makeMeta({
      sources: [{ dataset_id: "test_dem", title, attribution: [attribution], retrieved_at: "2026-12-20T07:00:00Z" }],
    });
    const { user } = renderEvidence(makeCell({ source_ids: ["test_dem"] }), meta);

    const content = await openSection(user, "한계와 출처");

    expect(within(content).getByText(title)).toBeVisible();
    expect(within(content).getByText(attribution)).toBeVisible();
  });
});
