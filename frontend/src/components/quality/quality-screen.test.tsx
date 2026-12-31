import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Dataset, Meta } from "@/lib/api";
import { setLanguage } from "@/lib/i18n/language";
import { makeDataset, makeDatasets, makeMeta, makeQualityCheck, qualityOf } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { installMatchMedia } from "@/test-utils/match-media";
import { QualityScreen } from "./quality-screen";

type Answer = () => Response;

const datasetsAnswer = (datasets: readonly Dataset[]): Answer => () => jsonResponse({ datasets });
const metaAnswer = (meta: Meta): Answer => () => jsonResponse(meta);
const apiError = (status: number, code: string, message: string): Answer => () =>
  jsonResponse({ error: { code, message, details: null } }, { status });

function open(datasets: Answer = datasetsAnswer(makeDatasets()), meta: Answer = metaAnswer(makeMeta())) {
  const fetchMock = stubFetch({ "/api/v1/datasets": datasets, "/api/v1/meta": meta });
  render(<QualityScreen />);
  return fetchMock;
}

const summaryTable = () => screen.findByRole("table", { name: /제공 기관, 받은 날짜/ });
const card = (title: string) => screen.getByRole("article", { name: title });
const toggle = (title: string) => within(card(title)).getByRole("button", { name: new RegExp(`^${title} 자세한 내용`) });
/** 같은 이름의 자료가 표와 자세히에 있으므로 표의 줄을 고른다. */
const row = async (title: string) =>
  within(await summaryTable()).getByRole("rowheader", { name: new RegExp(`^${title}`) }).closest("tr") as HTMLElement;
/** 카드의 항목 이름(dt)을 화면에 놓인 순서대로. 이름 아래의 것과 접는 항목 안의 것을 모두 센다. */
const terms = (title: string) => [...card(title).querySelectorAll("dt")].map((node) => node.textContent);
/** 카드에서 항목 이름에 딸린 값. 같은 이름이 두 번 있으면 실패한다. */
const fact = (title: string, term: string) =>
  within(card(title)).getByText(term, { selector: "dt" }).nextElementSibling as HTMLElement;

/** 쓰임부터 출처 링크까지. `쓰지 않은 까닭`은 있는 자료에만 있다. */
const TERMS = {
  ko: ["쓰임", "쓰지 않은 까닭", "덮는 범위", "좌표계", "처리할 때의 좌표계", "처리 과정", "기하 유형", "해상도", "위치 오차", "자료 상태", "이용 조건 원문", "출처 표기", "주의 사항", "출처 링크"],
  en: ["Use", "Why it is not used", "Coverage", "Coordinate system", "Coordinate system used here", "Processing", "Geometry type", "Resolution", "Position error", "Data status", "Terms of use (original)", "Attribution", "Cautions", "Source link"],
} as const;
const UNUSED_HEADING = { ko: "분석에 쓰지 않은 자료", en: "Data not used in the analysis" } as const;

describe("자료 품질 화면", () => {
  it("제목과 안내 두 문장, 지도로 돌아가는 링크를 보인다", async () => {
    open();

    expect(screen.getByRole("heading", { level: 1, name: "자료 품질과 이용 조건" })).toBeInTheDocument();
    expect(screen.getByText("분석에 쓰는 자료의 출처, 검사 결과, 빈 값을 보여 줍니다.")).toBeInTheDocument();
    expect(
      screen.getByText("검사 결과는 자료를 읽을 때 조심할 곳을 알려 주는 것이며, 합친 품질 점수는 만들지 않습니다."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "지도로 돌아가기" })).toHaveAttribute("href", "/");
    await summaryTable();
  });

  it("두 요청을 받는 동안 각각 불러오는 중을 알린다", () => {
    stubFetch({ "/api/v1/datasets": () => new Promise(() => {}), "/api/v1/meta": () => new Promise(() => {}) });
    render(<QualityScreen />);

    // 빈 알림 영역(언어 스위치의 것)은 빼고 본다.
    const announced = screen.getAllByRole("status").map((node) => node.textContent).filter(Boolean);
    expect(announced).toEqual(["불러오는 중입니다.", "불러오는 중입니다."]);
  });

  it("표를 쓴 자료와 쓰지 않은 자료로 나누고 모르는 값을 알려지지 않음이라 적는다", async () => {
    open();

    const table = await summaryTable();
    expect(within(table).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([
      "자료", "제공 기관", "받은 날짜", "기준 시점", "수량", "이용 조건", "검사",
    ]);
    const groups = [...table.querySelectorAll('th[scope="rowgroup"]')].map((cell) => cell.textContent);
    expect(groups).toEqual(["분석에 쓴 자료", "분석에 쓰지 않은 자료위험도 계산에는 쓰지 않았습니다."]);
    const dem = await row("시험용 표고");
    expect(within(dem).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
      "시험 제공 기관", "2026. 12. 20.", "2021", "1,234,567화소", "확인함", "확인 필요 0 · 실패 0 · 통과 1",
    ]);
    const other = await row("시험용 자료");
    expect(within(other).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
      "시험 제공 기관", "2026. 12. 20.", "알려지지 않음", "42건", "확인하지 못함", "확인 필요 1 · 실패 0 · 통과 1",
    ]);
    const unused = await row("시험용 겹쳐 보기 자료");
    expect(within(unused).getAllByRole("cell").map((cell) => cell.textContent)).toEqual([
      "시험 제공 기관", "아직 받지 않음", "2021", "아직 받지 않음", "확인함", "아직 받지 않음",
    ]);
  });

  it("실제 자료가 아니면 자료 이름 옆에 상태를 적는다", async () => {
    open(datasetsAnswer([makeDataset(), makeDataset({ dataset_id: "real", title: "시험 실측", data_status: "real" })]));

    expect(await row("시험용 표고")).toHaveTextContent("시뮬레이션 데이터");
    expect(await row("시험 실측")).not.toHaveTextContent("실제 자료");
  });

  it("확인 필요가 있는 자료만 처음부터 펼친다", async () => {
    open();
    await summaryTable();

    expect(toggle("시험용 자료")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("시험용 표고")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("시험용 겹쳐 보기 자료")).toHaveAttribute("aria-expanded", "false");
  });

  it("카탈로그의 값과 출처 링크를 보이고, 모르는 값은 알려지지 않음이라 적는다", async () => {
    open();
    await summaryTable();
    const user = userEvent.setup();
    await user.click(toggle("시험용 표고"));

    const facts = within(card("시험용 표고"));
    const value = (term: string) => facts.getByText(term, { selector: "dt" }).nextElementSibling;
    expect(value("쓰임")).toHaveTextContent("시험용 쓰임 설명입니다.");
    expect(value("덮는 범위")).toHaveTextContent("시험용 범위 설명입니다.");
    expect(value("좌표계")).toHaveTextContent("EPSG:4326");
    expect(value("처리할 때의 좌표계")).toHaveTextContent("EPSG:5179");
    expect(value("처리 과정")).toHaveTextContent("시험용 처리 과정 설명입니다.");
    expect(value("위치 오차")).toHaveTextContent("시험용 위치 오차 설명입니다.");
    expect(value("기하 유형")).toHaveTextContent("Raster");
    expect(value("해상도")).toHaveTextContent("10m");
    expect(value("자료 상태")).toHaveTextContent("시뮬레이션 데이터");
    expect(value("이용 조건 원문")).toHaveTextContent("시험용 이용 조건 원문입니다.");
    expect(value("출처 표기")).toHaveTextContent("시험용 출처 표기");
    expect(value("주의 사항")).toHaveTextContent("시험용 주의 사항입니다.");
    const link = within(value("출처 링크") as HTMLElement).getByRole("link");
    expect(link).toHaveAttribute("href", "https://example.test/dem");
    expect(link).toHaveAttribute("target", "_blank");

    const other = within(card("시험용 자료"));
    for (const term of ["좌표계", "기하 유형", "해상도", "위치 오차", "이용 조건 원문", "출처 표기", "주의 사항"]) {
      expect(other.getByText(term, { selector: "dt" }).nextElementSibling).toHaveTextContent("알려지지 않음");
    }
    expect(fact("시험용 자료", "처리할 때의 좌표계")).toHaveTextContent("좌표를 쓰지 않음");
  });

  it("검사는 확인 필요를 먼저 보이고 통과는 접어 둔다", async () => {
    open();
    await summaryTable();
    const user = userEvent.setup();
    const other = within(card("시험용 자료"));

    const problems = other.getByRole("list", { name: "검사 결과" });
    expect(problems).toHaveTextContent("확인 필요 시험용 확인 필요 검사 문장입니다.");
    expect(problems).toHaveTextContent("기대값: 차이 10% 이하");
    expect(problems).not.toHaveTextContent("시험용 통과 검사 문장입니다.");
    const passed = other.getByRole("button", { name: "통과한 검사 1건" });
    expect(passed).toHaveAttribute("aria-expanded", "false");
    expect(other.getByText("시험용 통과 검사 문장입니다.")).not.toBeVisible();

    await user.click(passed);

    expect(other.getByText("시험용 통과 검사 문장입니다.")).toBeVisible();
  });

  it("문제 항목은 10개까지 보이고 나머지는 눌러서 본다", async () => {
    open();
    await summaryTable();
    const user = userEvent.setup();
    const other = within(card("시험용 자료"));

    expect(other.getByText("시험 항목 10")).toBeInTheDocument();
    expect(other.queryByText("시험 항목 11")).not.toBeInTheDocument();
    expect(other.queryByText(/일부만 보입니다/)).not.toBeInTheDocument();
    const more = other.getByRole("button", { name: "나머지 2개 보기" });
    expect(more).toHaveAttribute("aria-expanded", "false");

    await user.click(more);

    expect(other.getByText("시험 항목 12")).toBeInTheDocument();
    expect(other.getByRole("button", { name: "처음 10개만 보기" })).toHaveAttribute("aria-expanded", "true");
  });

  it("서버가 항목을 자른 검사에는 일부만 보인다고 적는다", async () => {
    const items = [...Array.from({ length: 50 }, (_, index) => `시험 항목 ${index + 1}`), "… 외 4건"];
    open(datasetsAnswer([makeDataset({ quality: qualityOf([makeQualityCheck({ status: "warn", items })]) })]));
    await summaryTable();
    const dem = within(card("시험용 표고"));

    expect(dem.getByText("일부만 보입니다. 이 밖에 4건이 더 있습니다.")).toBeInTheDocument();
    expect(dem.queryByText("… 외 4건")).not.toBeInTheDocument();
    expect(dem.getByRole("button", { name: "나머지 40개 보기" })).toBeInTheDocument();
  });

  it("분석에 쓴 자료는 쓰임을 이름 아래에 보이고 표에서는 되풀이하지 않는다", async () => {
    open();
    await summaryTable();

    expect(toggle("시험용 표고")).toHaveAttribute("aria-expanded", "false");
    expect(fact("시험용 표고", "쓰임")).toBeVisible();
    expect(fact("시험용 표고", "쓰임")).toHaveTextContent("시험용 쓰임 설명입니다.");
    expect(fact("시험용 표고", "주의 사항")).not.toBeVisible();
    expect(terms("시험용 표고")).toEqual(TERMS.ko.filter((term) => term !== "쓰지 않은 까닭"));
  });

  it("쓰지 않은 자료는 쓰임과 까닭을 이름 아래에 보이고 주의 사항은 표에 둔다. 받지 않았으면 그렇게 적는다", async () => {
    open();
    await summaryTable();
    const user = userEvent.setup();
    const unused = within(card("시험용 겹쳐 보기 자료"));
    const notes = fact("시험용 겹쳐 보기 자료", "주의 사항");

    expect(fact("시험용 겹쳐 보기 자료", "쓰임")).toHaveTextContent("시험용으로 겹쳐 보는 데 쓴다는 설명입니다.");
    expect(fact("시험용 겹쳐 보기 자료", "쓰임")).toBeVisible();
    expect(fact("시험용 겹쳐 보기 자료", "쓰지 않은 까닭")).toHaveTextContent("시험용으로 쓰지 않은 까닭입니다.");
    expect(fact("시험용 겹쳐 보기 자료", "쓰지 않은 까닭")).toBeVisible();
    expect(unused.getByText("아직 받지 않음")).toBeVisible();
    expect(unused.queryByRole("note")).not.toBeInTheDocument();
    expect(unused.queryByText("검사 결과")).not.toBeInTheDocument();
    expect(notes).toHaveTextContent("시험용으로 겹쳐 보는 자료입니다.");
    expect(notes).not.toBeVisible();

    await user.click(toggle("시험용 겹쳐 보기 자료"));

    expect(notes).toBeVisible();
  });

  it("분석에 쓴 자료인데 지금 목록이 빼는 자료면 까닭은 표에 둔다", async () => {
    open(datasetsAnswer([makeDataset({ in_analysis: false, exclusion_reason: "시험용 까닭입니다." })]));
    await summaryTable();

    expect(fact("시험용 표고", "쓰임")).toBeVisible();
    expect(fact("시험용 표고", "쓰지 않은 까닭")).not.toBeVisible();
    expect(fact("시험용 표고", "쓰지 않은 까닭")).toHaveTextContent("시험용 까닭입니다.");
    expect(terms("시험용 표고")).toEqual([...TERMS.ko]);
  });

  it("나누지 않으면 이름 아래에는 두지 않고 모든 줄을 접는 항목 안에 정한 순서로 둔다", async () => {
    const message = "분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.";
    open(undefined, apiError(503, "data_not_ready", message));
    await summaryTable();
    await screen.findByText(message);

    const inside = (dataset: string) =>
      [...document.getElementById(`quality-${dataset}-content`)!.querySelectorAll("dt")].map((node) => node.textContent);
    expect(inside("test_unused")).toEqual([...TERMS.ko]);
    expect(terms("시험용 겹쳐 보기 자료")).toEqual([...TERMS.ko]);
    expect(inside("test_dem")).toEqual(TERMS.ko.filter((term) => term !== "쓰지 않은 까닭"));
  });

  it.each(["ko", "en"] as const)("인쇄하는 동안 %s 화면에서 새 줄이 모두 보인다", async (language) => {
    setLanguage(language);
    open();
    await screen.findByRole("heading", { level: 3, name: UNUSED_HEADING[language] });

    act(() => void window.dispatchEvent(new Event("beforeprint")));

    expect(terms("시험용 겹쳐 보기 자료")).toEqual([...TERMS[language]]);
    for (const term of TERMS[language]) expect(fact("시험용 겹쳐 보기 자료", term)).toBeVisible();
    const [processingCrs, positionError] = [TERMS[language][4]!, TERMS[language][8]!];
    expect(fact("시험용 자료", processingCrs)).toHaveTextContent(language === "ko" ? "좌표를 쓰지 않음" : "Coordinates not used");
    expect(fact("시험용 자료", positionError)).toHaveTextContent(language === "ko" ? "알려지지 않음" : "Unknown");
    expect(fact("시험용 표고", processingCrs)).toHaveTextContent("EPSG:5179");

    act(() => void window.dispatchEvent(new Event("afterprint")));
  });

  it("수집 기록에 문제가 있으면 서버의 설명을 보이고 받지 않았다고 하지 않는다", async () => {
    const problem = "수집 기록에 적힌 결과 파일이 없습니다: dem.tif";
    open(datasetsAnswer([makeDataset({ fetched: false, retrieved_at: null, record_count: null, quality: null, problem })]));
    await summaryTable();

    expect(await row("시험용 표고")).toHaveTextContent(problem);
    expect(within(card("시험용 표고")).getByRole("note")).toHaveTextContent(problem);
    expect(screen.queryByText("아직 받지 않음")).not.toBeInTheDocument();
  });

  it("분석에 넣지 못한 입력의 이름과 이유를 보인다", async () => {
    open();

    const section = await screen.findByRole("region", { name: "분석에 넣지 못한 입력" });
    expect(await within(section).findByText("시험용 지질 자료가 없는 이유입니다.")).toBeInTheDocument();
    expect(within(section).getByText("토양", { selector: "dt" })).toBeInTheDocument();
    expect(
      within(section).getByText("없는 자료는 추정해서 채우지 않았습니다. 자료가 없어 데이터 신뢰도에서 감점한 항목은 지도에서 격자를 누르면 볼 수 있습니다."),
    ).toBeInTheDocument();
  });

  it("넣지 못한 입력이 없으면 그렇다고만 적는다", async () => {
    open(undefined, metaAnswer(makeMeta({ missing_inputs: [] })));

    expect(await screen.findByText("분석에 넣지 못한 입력이 없습니다.")).toBeInTheDocument();
    expect(screen.queryByText(/감점한 항목은/)).not.toBeInTheDocument();
  });

  it("분석 결과가 없으면 자료 목록은 나누지 않고 보이며 그 자리에 서버의 안내를 적는다", async () => {
    const message = "분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.";
    open(undefined, apiError(503, "data_not_ready", message));

    const table = await summaryTable();
    expect(table.querySelector('th[scope="rowgroup"]')).toBeNull();
    expect(screen.queryByText("위험도 계산에는 쓰지 않았습니다.")).not.toBeInTheDocument();
    expect(card("시험용 표고")).toBeInTheDocument();
    const section = screen.getByRole("region", { name: "분석에 넣지 못한 입력" });
    expect(await within(section).findByText(message)).toBeInTheDocument();
    expect(within(section).queryByText("분석 정보를 불러오지 못했습니다.")).not.toBeInTheDocument();
  });

  it("자료 목록만 실패하면 넣지 못한 입력은 보이고, 다시 시도하면 목록을 받는다", async () => {
    let calls = 0;
    const datasets: Answer = () => {
      calls += 1;
      return calls === 1
        ? apiError(500, "catalog_unavailable", "데이터 카탈로그를 읽을 수 없습니다.")()
        : datasetsAnswer(makeDatasets())();
    };
    open(datasets);
    const user = userEvent.setup();

    expect(await screen.findByText("데이터 카탈로그를 읽을 수 없습니다.")).toBeInTheDocument();
    expect(screen.getByText("자료 목록을 불러오지 못했습니다.")).toBeInTheDocument();
    expect(await screen.findByText("시험용 지질 자료가 없는 이유입니다.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "자료 목록 다시 시도" }));

    expect(await summaryTable()).toBeInTheDocument();
    expect(calls).toBe(2);
  });

  it("분석 정보만 실패하면 목록은 한 목록으로 보이고, 다시 시도하면 나눈다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    let calls = 0;
    const meta: Answer = () => {
      calls += 1;
      if (calls === 1) throw new TypeError("연결할 수 없음");
      return metaAnswer(makeMeta())();
    };
    open(undefined, meta);
    const user = userEvent.setup();

    const table = await summaryTable();
    expect(table.querySelector('th[scope="rowgroup"]')).toBeNull();
    expect(await screen.findByText("분석 정보를 불러오지 못했습니다.")).toBeInTheDocument();
    expect(screen.getByText("서버에 연결하지 못했습니다. 서버가 켜져 있는지 확인한 뒤 다시 시도해 주세요.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "분석 정보 다시 시도" }));

    expect(await screen.findByText("시험용 지질 자료가 없는 이유입니다.")).toBeInTheDocument();
    expect((await summaryTable()).querySelectorAll('th[scope="rowgroup"]')).toHaveLength(2);
  });

  it("다시 나눠 그려도 사용자가 펴고 접은 상태를 지킨다", async () => {
    let answerMeta: (response: Response) => void = () => {};
    stubFetch({
      "/api/v1/datasets": datasetsAnswer(makeDatasets()),
      "/api/v1/meta": () => new Promise<Response>((resolve) => (answerMeta = resolve)),
    });
    render(<QualityScreen />);
    await summaryTable();
    const user = userEvent.setup();
    await user.click(toggle("시험용 표고"));
    await user.click(toggle("시험용 자료"));

    await act(async () => answerMeta(jsonResponse(makeMeta())));

    expect(await screen.findByRole("heading", { level: 3, name: "분석에 쓴 자료" })).toBeInTheDocument();
    expect(toggle("시험용 표고")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("시험용 자료")).toHaveAttribute("aria-expanded", "false");
  });

  it("인쇄하는 동안은 접어 둔 내용과 남은 항목까지 펴고, 표 대신 쌓아 보인다", async () => {
    open();
    await summaryTable();
    const other = within(card("시험용 자료"));

    act(() => void window.dispatchEvent(new Event("beforeprint")));

    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(toggle("시험용 표고")).toHaveAttribute("aria-expanded", "true");
    expect(other.getByText("시험용 통과 검사 문장입니다.")).toBeVisible();
    expect(other.getByText("시험 항목 12")).toBeInTheDocument();

    act(() => void window.dispatchEvent(new Event("afterprint")));

    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(toggle("시험용 표고")).toHaveAttribute("aria-expanded", "false");
    expect(other.queryByText("시험 항목 12")).not.toBeInTheDocument();
  });

  it("좁은 화면에서는 표 대신 자료마다 세로로 쌓는다", async () => {
    installMatchMedia(360);
    open();

    const value = async (title: string, term: string) => {
      const item = (await screen.findAllByRole("listitem")).find((node) => node.textContent?.startsWith(title))!;
      return within(item).getByText(term, { selector: "dt" }).nextElementSibling?.textContent;
    };
    expect(await value("시험용 표고", "수량")).toBe("1,234,567화소");
    expect(await value("시험용 겹쳐 보기 자료", "받은 날짜")).toBe("아직 받지 않음");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 3, name: "분석에 쓰지 않은 자료" })).toHaveLength(2);
  });

  it("카탈로그가 비었으면 그렇게 알린다", async () => {
    open(datasetsAnswer([]));

    expect(await screen.findByText("등록된 자료가 없습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("합친 점수·등급·순위나 믿을 만하다는 판단을 만들지 않는다", async () => {
    open();
    await summaryTable();
    await screen.findByText("시험용 지질 자료가 없는 이유입니다.");

    const text = screen.getByRole("main").textContent ?? "";
    expect(text).not.toMatch(/등급|순위|정확함|신뢰할 수|우수|양호|\d+\s*점/);
  });
});
