import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ValidationSummary } from "@/components/validation/validation-summary";
import type { Captured, Validation } from "@/lib/api";
import { makeMeta } from "@/test-utils/api-fixtures";

function validation(overrides: Partial<Validation> = {}): Validation {
  const base = makeMeta().validation;
  if (base === null) throw new Error("fixture");
  return { ...base, ...overrides };
}

const captured = (area_percent: number, site_percent: number | null, low: number | null, high: number | null): Captured => ({
  area_percent,
  site_percent,
  low,
  high,
});

const tableNamed = (name: RegExp) => screen.getByRole("table", { name });
const cells = (row: HTMLElement) => within(row).getAllByRole("cell").map((cell) => cell.textContent);
const rowOf = (table: HTMLElement, label: string) => within(table).getByRole("row", { name: new RegExp(`^${label}`) });

const MAIN = /숨긴 유산이 들어온 비율/;
const FAR = /알려진 유산이 가까이 없을 때/;

describe("검증 방법 안내", () => {
  it("'얼마나 맞는지 확인한 방법' 아래에 방법을 두 문장으로 적고 응답 값을 쓴다", () => {
    render(<ValidationSummary validation={validation()} />);

    expect(screen.getByRole("heading", { level: 3, name: "얼마나 맞는지 확인한 방법" })).toBeInTheDocument();
    expect(
      screen.getByText("확인 방법은 ‘시험용 검증 방법’이며, 유산 138건을 유산이 있는 블록 10곳으로 나눠 확인했습니다."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("블록마다 그 안의 유산과, 그 유산에서 1km 안에 있는 유산까지 숨기고 계산해, 그 블록의 유산이 점수가 높은 땅에 들어왔는지 봤습니다."),
    ).toBeInTheDocument();
  });

  it("상위 5·15·35·65% 면적에 들어온 비율과 범위를, 근접도만 쓴 경우와 무작위를 나란히 둔다", () => {
    render(<ValidationSummary validation={validation()} />);

    const table = tableNamed(MAIN);
    expect(within(table).getAllByRole("columnheader").map((node) => node.textContent)).toEqual([
      "상위 면적",
      "전체 지수",
      "근접도만 쓴 경우",
      "무작위",
    ]);
    expect(within(table).getAllByRole("rowheader").map((node) => node.textContent)).toEqual(["5%", "15%", "35%", "65%"]);
    const row = cells(rowOf(table, "15%"));
    expect(row[0]).toContain("50.0%");
    expect(row[0]).toContain("40.0–60.0%");
    expect(row[1]).toContain("46.0%");
    expect(row[1]).toContain("36.0–56.0%");
    expect(row[2]).toContain("15.0%");
    expect(table).toHaveTextContent("90% 범위");
  });

  it("범위가 null이면 '–'로 보이고 화면 낭독기에는 '값 없음'으로 읽힌다", () => {
    render(<ValidationSummary validation={validation()} />);

    const random = within(rowOf(tableNamed(MAIN), "5%")).getAllByRole("cell")[2] as HTMLElement;

    expect(random).toHaveTextContent("5.0%");
    expect(within(random).getByText("–")).toHaveAttribute("aria-hidden", "true");
    expect(within(random).getByText("값 없음")).toHaveClass("sr-only");
    expect(random.textContent).not.toContain("0.0–");
  });

  it("비율 자체가 null이면 0으로 적지 않는다", () => {
    const empty = [5, 15, 35, 65].map((area) => captured(area, null, null, null));
    render(<ValidationSummary validation={validation({ captured: empty })} />);

    const full = within(rowOf(tableNamed(MAIN), "5%")).getAllByRole("cell")[0] as HTMLElement;

    expect(within(full).getAllByText("–")).toHaveLength(2);
    expect(full).not.toHaveTextContent("0%");
  });

  it("알려진 유산이 가까이 없을 때는 1·2·3·5km의 상위 15%를 전체와 환경 유사도만으로 보인다", () => {
    render(<ValidationSummary validation={validation()} />);

    const table = tableNamed(FAR);
    expect(within(table).getAllByRole("columnheader").map((node) => node.textContent)).toEqual([
      "뺀 거리",
      "전체 지수",
      "환경 유사도만 쓴 경우",
    ]);
    expect(within(table).getAllByRole("rowheader").map((node) => node.textContent)).toEqual(["1km", "2km", "3km", "5km"]);
    const row = cells(rowOf(table, "1km"));
    expect(row[0]).toContain("50.0%");
    expect(row[0]).toContain("40.0–60.0%");
    expect(row[1]).toContain("30.0%");
    expect(row[1]).toContain("20.0–40.0%");
    expect(screen.getByText(/무작위로 고르면 15\.0%입니다/)).toBeInTheDocument();
  });

  it("전체 지수가 무작위보다 낮은 거리는 글자로 표시해 숨기지 않는다", () => {
    const by_distance = validation().by_distance.map((entry) =>
      entry.buffer_m === 5000 ? { ...entry, full: [captured(15, 4.4, 2, 8.2)] } : entry,
    );
    render(<ValidationSummary validation={validation({ by_distance })} />);

    const table = tableNamed(FAR);
    expect(rowOf(table, "5km")).toHaveTextContent("무작위보다 낮음");
    expect(rowOf(table, "3km")).not.toHaveTextContent("무작위보다 낮음");
  });

  it("findings와 caveats를 그대로 보인다", () => {
    render(
      <ValidationSummary
        validation={validation({ findings: ["첫 해석 문장.", "둘째 해석 문장."], caveats: ["주의 문장."] })}
      />,
    );

    for (const text of ["첫 해석 문장.", "둘째 해석 문장.", "주의 문장."]) {
      expect(screen.getByText(text)).toBeInTheDocument();
    }
  });

  it("연도별 결과는 표로 만들지 않고, 정확도나 적중률이라는 말을 쓰지 않는다", () => {
    const { container } = render(<ValidationSummary validation={validation()} />);

    expect(screen.getAllByRole("table")).toHaveLength(2);
    expect(container.textContent).not.toContain("1975");
    expect(container.textContent).not.toMatch(/정확도|적중|확률/);
  });

  it("제목 단계가 건너뛰지 않는다", () => {
    render(<ValidationSummary validation={validation()} />);

    const levels = screen.getAllByRole("heading").map((node) => Number(node.tagName.slice(1)));
    expect(levels).toEqual([3, 4, 4, 4, 4]);
  });

  it("findings와 caveats가 비어 있으면 그 제목도 두지 않는다", () => {
    render(<ValidationSummary validation={validation({ findings: [], caveats: [] })} />);

    expect(screen.getAllByRole("heading").map((node) => node.textContent)).toEqual([
      "얼마나 맞는지 확인한 방법",
      "숨긴 유산이 들어온 비율",
      "알려진 유산이 가까이 없을 때",
    ]);
  });

  it("검증을 하지 않은 분석이면 그렇게 적고 표를 두지 않는다", () => {
    render(<ValidationSummary validation={null} />);

    expect(screen.getByRole("heading", { level: 3, name: "얼마나 맞는지 확인한 방법" })).toBeInTheDocument();
    expect(screen.getByText("이 분석은 검증을 하지 않고 만들었습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
