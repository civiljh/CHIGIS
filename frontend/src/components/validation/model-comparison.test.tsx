import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ModelComparisonSection } from "@/components/validation/model-comparison";
import type { ModelComparison } from "@/lib/api";
import { makeMeta } from "@/test-utils/api-fixtures";

function comparison(): ModelComparison {
  const value = makeMeta().model_comparison;
  if (value === null) throw new Error("시험용 자료에 모델 비교가 없습니다.");
  return value;
}

const toggle = () => screen.getByRole("button", { name: /기계학습 모델로 바꿔 본 결과/ });
const table = (area: string) => screen.getByRole("table", { name: `상위 ${area} 면적에 들어온 유산의 비율` });
const rowOf = (area: string, model: string) =>
  within(table(area)).getByRole("rowheader", { name: model }).closest("tr") as HTMLElement;

async function renderOpen(value: ModelComparison = comparison()) {
  render(<ModelComparisonSection comparison={value} />);
  await userEvent.click(toggle());
}

describe("모델 비교 묶음", () => {
  it("비교가 없으면 아무것도 그리지 않는다", () => {
    const { container } = render(<ModelComparisonSection comparison={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("처음에는 접혀 있고, 위험도에 쓰지 않았다는 말이 제목 옆에 보인다", () => {
    render(<ModelComparisonSection comparison={comparison()} />);

    expect(toggle()).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("heading", { level: 3, name: /기계학습 모델로 바꿔 본 결과/ })).toHaveTextContent(
      "위험도에 쓰지 않음",
    );
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("펼치면 두 문장이 먼저 보이고, 표 두 개의 머리글과 줄 제목이 응답의 순서다", async () => {
    await renderOpen();

    const sentences = [
      "환경 유사도를 랜덤 포레스트, XGBoost, 두 모델의 평균으로 바꿔 같은 방법으로 확인했습니다.",
      "지금 보이는 위험도에는 이 모델들을 쓰지 않았습니다.",
    ];
    const content = document.getElementById("model-comparison-content") as HTMLElement;
    expect(content.textContent).toMatch(new RegExp(`^${sentences.join("")}`));
    expect(screen.getByText(/아래 두 표는 숨긴 유산에서 1km 안에 있는 유산까지 빼고 계산한 전체 지수의 결과입니다\./)).toBeInTheDocument();
    for (const area of ["15%", "65%"]) {
      expect(within(table(area)).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([
        "모델",
        "비율과 90% 범위",
        "지금 방식과의 차이(%p)와 90% 범위",
      ]);
      expect(within(table(area)).getAllByRole("rowheader").map((cell) => cell.textContent)).toEqual([
        "지금 방식(구간별 비율)",
        "랜덤 포레스트",
        "XGBoost",
        "두 모델의 평균",
      ]);
    }
  });

  it("비율과 범위, 지금 방식과의 차이를 글자로 적는다", async () => {
    await renderOpen();

    expect(rowOf("15%", "지금 방식(구간별 비율)")).toHaveTextContent("40.0%30.0–50.0%기준");
    expect(rowOf("15%", "랜덤 포레스트")).toHaveTextContent("41.0%31.0–51.0%+1.0%p−2.0~+4.0%p차이가 있다고 말할 수 없음");
    expect(rowOf("15%", "XGBoost")).toHaveTextContent("−10.0%p−20.0~−5.0%p");
    expect(rowOf("15%", "두 모델의 평균")).toHaveTextContent("+12.0%p+10.0~+20.0%p");
    // 범위의 끝이 0.0이거나 차이가 0이어도 0을 포함한 것이다.
    expect(rowOf("65%", "랜덤 포레스트")).toHaveTextContent("+1.0%p0.0~+2.0%p차이가 있다고 말할 수 없음");
    expect(rowOf("65%", "두 모델의 평균")).toHaveTextContent("0.0%p−1.0~+1.0%p차이가 있다고 말할 수 없음");
    expect(within(table("15%")).getAllByText("차이가 있다고 말할 수 없음")).toHaveLength(1);
    expect(within(table("65%")).getAllByText("차이가 있다고 말할 수 없음")).toHaveLength(2);
  });

  it("표 아래에 난수 시작값의 폭보다 작은 차이를 읽지 않는다고 적고, 서버의 문장을 그대로 보인다", async () => {
    await renderOpen();

    expect(screen.getByText(/범위가 0을 벗어나도, 난수 시작값만 바꿨을 때/)).toHaveTextContent(
      "범위가 0을 벗어나도, 난수 시작값만 바꿨을 때 달라지는 폭보다 작은 차이는 모델의 차이로 읽지 않습니다. 폭은 아래 해석에 있습니다.",
    );
    expect(screen.getByText("시험용 채택 기준 문장입니다.")).toBeInTheDocument();
    expect(screen.getByText("시험용 비교 해석 문장입니다.")).toBeInTheDocument();
    expect(screen.getByText("시험용 비교 주의 문장입니다.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 4, name: "결과 해석" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 4, name: "주의할 점" })).toBeInTheDocument();
    // 설정과 채택 이유는 화면에 적지 않는다.
    expect(screen.queryByText("시험용 채택 이유 문장입니다.")).not.toBeInTheDocument();
  });

  it("충족한 모델이 없으면 모두 '충족하지 않음'이고 적용하지 않았다는 말은 적지 않는다", async () => {
    await renderOpen();

    expect(screen.getByText("랜덤 포레스트: 충족하지 않음")).toBeInTheDocument();
    expect(screen.getByText("XGBoost: 충족하지 않음")).toBeInTheDocument();
    expect(screen.getByText("두 모델의 평균: 충족하지 않음")).toBeInTheDocument();
    expect(screen.queryByText(/이번 분석에는 적용하지 않았습니다/)).not.toBeInTheDocument();
  });

  it("충족한 모델이 있으면 그래도 이번 분석에는 적용하지 않았다고 적는다", async () => {
    const value = comparison();
    await renderOpen({
      ...value,
      adoption: {
        ...value.adoption,
        models: value.adoption.models.map((item) => ({ ...item, met: item.key === "xgboost" })),
      },
    });

    expect(screen.getByText("XGBoost: 충족함")).toBeInTheDocument();
    expect(screen.getByText("랜덤 포레스트: 충족하지 않음")).toBeInTheDocument();
    expect(screen.getByText("충족해도 이번 분석에는 적용하지 않았습니다.")).toBeInTheDocument();
  });

  it("1km 완충의 결과가 없으면 표 대신 그렇다고 적고 나머지는 보인다", async () => {
    const value = comparison();
    await renderOpen({ ...value, by_buffer: value.by_buffer.filter((entry) => entry.buffer_m !== 1000) });

    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.getByText("숨긴 유산에서 1km 안에 있는 유산까지 빼고 계산한 결과가 없어 표를 보일 수 없습니다.")).toBeInTheDocument();
    expect(screen.queryByText(/난수 시작값만/)).not.toBeInTheDocument();
    expect(screen.getByText("시험용 비교 해석 문장입니다.")).toBeInTheDocument();
  });

  it("값이 없으면 '–'와 '값 없음'으로 적고 0으로 바꾸지 않는다", async () => {
    const value = comparison();
    await renderOpen({
      ...value,
      by_buffer: value.by_buffer.map((entry) => ({
        ...entry,
        full: {
          ...entry.full,
          xgboost: entry.full.xgboost.map((item) => ({ ...item, site_percent: null, low: null, high: null })),
        },
        differences: { ...entry.differences, full: { ...entry.differences.full, ensemble: [] } },
      })),
    });

    const emptied = within(rowOf("15%", "XGBoost")).getAllByRole("cell")[0] as HTMLElement;
    expect(within(emptied).getAllByText("값 없음")).toHaveLength(2);
    expect(emptied).not.toHaveTextContent("%");
    const difference = within(rowOf("15%", "두 모델의 평균")).getAllByRole("cell")[1] as HTMLElement;
    expect(difference).toHaveTextContent("–값 없음");
    expect(difference).not.toHaveTextContent("기준");
  });

  it("접었다가 다시 펼 수 있다", async () => {
    await renderOpen();

    await userEvent.click(toggle());

    expect(toggle()).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
