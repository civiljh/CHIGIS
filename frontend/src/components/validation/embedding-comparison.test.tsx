import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EmbeddingComparisonSection } from "@/components/validation/embedding-comparison";
import type { EmbeddingResult } from "@/lib/api/embedding";
import type { FeatureStatus } from "@/lib/api/features";
import { makeEmbeddingResult, type TestLanguage } from "@/lib/embedding/testing";
import { resetFeatures, useFeature } from "@/lib/features/use-feature";
import { currentLanguage, setLanguage } from "@/lib/i18n/language";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const EMBEDDING = "/api/v1/embedding";
const SAME_ANALYSIS = "R0-000000test";
const NAME = /사전학습 위성 모델로 바꿔 본 결과/;

/** 서버처럼 요청한 언어로 답한다. */
const answer = (overrides: Partial<EmbeddingResult> = {}) => () =>
  jsonResponse({ available: true, result: makeEmbeddingResult(overrides, currentLanguage() as TestLanguage) });
const broken = () =>
  jsonResponse({ error: { code: "data_not_ready", message: "다시 만드세요.", details: null } }, { status: 503 });
const offline = () => {
  throw new TypeError("연결할 수 없음");
};

/** `embedding`에 준 답을 차례로 쓴다. 마지막 답은 되풀이한다. */
function serve(feature: FeatureStatus, ...embedding: (() => Response)[]) {
  const replies = embedding.length > 0 ? embedding : [answer()];
  return stubFetch({
    "/api/v1/features": () => jsonResponse({ georef: "missing", graph: "missing", oldmap: "missing", embedding: feature }),
    [EMBEDDING]: () => (replies.length > 1 ? replies.shift()! : replies[0]!)(),
  });
}

const requests = (fetchMock: ReturnType<typeof vi.fn>) =>
  fetchMock.mock.calls.filter(([url]) => String(url).includes(EMBEDDING));

/** 기능 상태가 도착했는지 볼 수 있게 함께 그린다. */
function Probe() {
  return <span data-testid="feature">{useFeature("embedding")}</span>;
}

beforeEach(() => resetFeatures());

const toggle = () => screen.findByRole("button", { name: NAME });
async function open(analysisId = SAME_ANALYSIS) {
  const view = render(<EmbeddingComparisonSection analysisId={analysisId} />);
  await userEvent.click(await toggle());
  return view;
}
const content = () => document.getElementById("embedding-comparison-content") as HTMLElement;
const table = (area: string) => screen.getByRole("table", { name: `상위 ${area} 면적에 들어온 유산의 비율` });
const rowOf = (area: string, method: string) =>
  within(table(area)).getByRole("rowheader", { name: method }).closest("tr") as HTMLElement;
const radio = (name: string) => screen.getByRole("radio", { name });
const loaded = () => screen.findByRole("table", { name: "상위 15% 면적에 들어온 유산의 비율" });
/** "견준 방법" 목록의 [이름, 설명] */
const methodList = () =>
  [...content().querySelectorAll("dl > div")].map((row) => [
    row.querySelector("dt")!.textContent,
    row.querySelector("dd")!.textContent,
  ]);
const METHODS = [
  ["지금 방식(구간별 비율)", "시험용 지금 방식 설명입니다."],
  ["둘레 값", "시험용 둘레 값 설명입니다."],
  ["자기 칸 값(참고)", "시험용 자기 칸 값 설명입니다."],
];

describe("위성 임베딩 묶음: 보일지와 받기", () => {
  it("결과가 없다고(missing) 하면 제목을 보이지 않고 받지도 않는다", async () => {
    const fetchMock = serve("missing");
    render(
      <>
        <Probe />
        <EmbeddingComparisonSection analysisId={SAME_ANALYSIS} />
      </>,
    );

    await waitFor(() => expect(screen.getByTestId("feature")).toHaveTextContent("missing"));
    expect(screen.queryByRole("button", { name: NAME })).not.toBeInTheDocument();
    expect(requests(fetchMock)).toHaveLength(0);
  });

  it("기능 상태를 받지 못하면 그리지 않는다", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("연결할 수 없음"))));
    const { container } = render(<EmbeddingComparisonSection analysisId={SAME_ANALYSIS} />);

    await act(async () => undefined);
    expect(container).toBeEmptyDOMElement();
  });

  it("펴기 전에는 결과를 받지 않고, 제목 아래의 판정 말도 없다", async () => {
    const fetchMock = serve("available");
    render(<EmbeddingComparisonSection analysisId={SAME_ANALYSIS} />);

    const button = await toggle();
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(button).not.toHaveTextContent("지수는 바꾸지 않았습니다");
    expect(screen.getByRole("heading", { level: 3, name: NAME })).toBeInTheDocument();
    expect(requests(fetchMock)).toHaveLength(0);
  });

  it("처음 펼 때 한 번 받고, 접었다 펴도 다시 받지 않는다", async () => {
    const fetchMock = serve("available");
    await open();
    await loaded();
    expect(requests(fetchMock)).toHaveLength(1);

    await userEvent.click(await toggle());
    expect(await toggle()).toHaveAttribute("aria-expanded", "false");
    expect(await toggle()).toHaveTextContent("기준을 충족하지 않아 지수는 바꾸지 않았습니다.");
    await userEvent.click(await toggle());

    expect(await loaded()).toBeInTheDocument();
    expect(requests(fetchMock)).toHaveLength(1);
  });

  it.each<[string, () => Response]>([
    ["available: false", () => jsonResponse({ available: false, result: null })],
    ["404", () => new Response("<!DOCTYPE html>", { status: 404 })],
  ])("받아 보니 결과가 없으면(%s) 묶음을 그리지 않는다", async (_, reply) => {
    serve("available", reply);
    const { container } = await open();

    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });

  it("깨진 결과는 제목을 보이고, 펴면 서버의 문장과 다시 시도를 보인다", async () => {
    const fetchMock = serve("broken", broken, answer());
    await open();

    expect(await within(content()).findByText("다시 만드세요.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "사전학습 위성 모델 결과 다시 시도" }));

    expect(await loaded()).toBeInTheDocument();
    expect(requests(fetchMock)).toHaveLength(2);
  });

  it("연결하지 못하면 알리고, 다시 시도하면 결과를 보인다", async () => {
    serve("available", offline, answer());
    await open();

    const notice = await within(content()).findByRole("note");
    expect(notice).toHaveTextContent("비교 결과를 불러오지 못했습니다.");
    expect(within(content()).getByRole("button", { name: "사전학습 위성 모델 결과 다시 시도" })).toHaveTextContent("다시 시도");
    await userEvent.click(within(content()).getByRole("button", { name: /다시 시도/ }));

    expect(await loaded()).toBeInTheDocument();
  });
});

describe("위성 임베딩 묶음: 내용", () => {
  it("무엇을 했는지 두 문장이 먼저 보이고 확률이 아니라고 적는다", async () => {
    serve("available");
    await open();
    await loaded();

    expect(content().textContent).toMatch(
      /^환경 유사도를, 구글의 AlphaEarth 위성 임베딩\(2020년, 10m\)과 지정유산 100건의 위치로 학습한 분류기의 값으로 바꾸고, 지금 방식과 같은 공간 블록 검증으로 견주었습니다\.비율은 빼 놓은 유산 가운데 그 면적에 들어온 비율이며 확률이 아닙니다\.견준 방법/,
    );
    expect(screen.getByText("아래 두 표는 빼 놓은 유산에서 1km 안에 있는 유산까지 빼고 계산한 결과입니다.")).toBeInTheDocument();
  });

  it("견준 방법마다 이름과 서버의 설명을 표 앞에 적고, 점수를 바꿔도 그대로다", async () => {
    serve("available");
    await open();
    await loaded();

    expect(methodList()).toEqual(METHODS);
    const heading = screen.getByRole("heading", { level: 4, name: "견준 방법" });
    const scope = screen.getByText(/^아래 두 표는/);
    expect(heading.compareDocumentPosition(scope) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    await userEvent.click(radio("환경 요소만"));
    expect(methodList()).toEqual(METHODS);
  });

  it("처음에는 전체 지수의 두 면적 표이며, 비율·범위·차이를 글자로 적는다", async () => {
    serve("available");
    await open();
    await loaded();

    expect(radio("전체 지수")).toBeChecked();
    for (const area of ["15%", "65%"]) {
      expect(within(table(area)).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual([
        "방법",
        "비율과 90% 범위",
        "지금 방식과의 차이(%p)와 90% 범위",
      ]);
      expect(within(table(area)).getAllByRole("rowheader").map((cell) => cell.textContent)).toEqual([
        "지금 방식(구간별 비율)",
        "둘레 값",
        "자기 칸 값(참고)",
      ]);
    }
    expect(rowOf("15%", "지금 방식(구간별 비율)")).toHaveTextContent("41.1%30.1–52.1%기준");
    expect(rowOf("15%", "둘레 값")).toHaveTextContent("52.2%40.2–64.2%+11.1%p+2.1~+20.1%p");
    expect(rowOf("65%", "둘레 값")).toHaveTextContent("82.3%71.3–92.3%+1.2%p−0.8~+3.2%p차이가 있다고 말할 수 없음");
    expect(within(table("15%")).queryByText("차이가 있다고 말할 수 없음")).not.toBeInTheDocument();
    expect(within(table("65%")).getAllByText("차이가 있다고 말할 수 없음")).toHaveLength(1);
    // 0m 완충의 수는 보이지 않는다.
    expect(content().textContent).not.toContain("99.");
  });

  it("참고 방법은 이름에 (참고)를 한 번만 붙이고 까닭을 그 줄 아래에 적는다", async () => {
    serve("available");
    await open();
    await loaded();

    expect(content().textContent).not.toContain("(참고)(참고)");
    for (const area of ["15%", "65%"]) {
      const reason = within(table(area)).getByText("시험용 참고 까닭 문장입니다.");
      expect(reason.closest("tr")).toBe(rowOf(area, "자기 칸 값(참고)").nextElementSibling);
    }
  });

  it("서버의 이름에 (참고)가 없으면 붙인다", async () => {
    const value = makeEmbeddingResult();
    serve("available", answer({ models: value.models.map((model) => (model.key === "own" ? { ...model, name: "자기 칸 값" } : model)) }));
    await open();
    await loaded();

    expect(within(table("15%")).getByRole("rowheader", { name: "자기 칸 값(참고)" })).toBeInTheDocument();
    expect(within(table("15%")).getByRole("rowheader", { name: "둘레 값" })).toBeInTheDocument();
    expect(methodList().map(([name]) => name)).toEqual(["지금 방식(구간별 비율)", "둘레 값", "자기 칸 값(참고)"]);
  });

  it("라디오를 고르면 두 표가 환경 요소만의 수로 바뀌고 다시 돌아온다", async () => {
    serve("available");
    await open();
    await loaded();

    await userEvent.click(radio("환경 요소만"));

    expect(radio("환경 요소만")).toBeChecked();
    expect(rowOf("15%", "둘레 값")).toHaveTextContent("44.4%34.4–54.4%+23.3%p+13.3~+33.3%p");
    expect(rowOf("65%", "둘레 값")).toHaveTextContent("72.2%62.2–82.2%−1.1%p−5.1~+2.9%p차이가 있다고 말할 수 없음");
    expect(within(table("65%")).getAllByText("차이가 있다고 말할 수 없음")).toHaveLength(2);
    expect(screen.queryByText("52.2%")).not.toBeInTheDocument();

    await userEvent.click(radio("전체 지수"));
    expect(rowOf("15%", "둘레 값")).toHaveTextContent("52.2%");
  });

  it("채택 기준, 판정과 이유, 결과 해석, 주의할 점, 출처를 차례로 적는다", async () => {
    serve("available");
    await open();
    await loaded();

    expect(screen.getByText("시험용 채택 기준 문장입니다.")).toBeInTheDocument();
    expect(screen.getByText("둘레 값: 충족하지 않음")).toBeInTheDocument();
    expect(screen.getByText("시험용 판정 이유 문장 하나입니다.")).toBeInTheDocument();
    expect(screen.getByText("시험용 판정 이유 문장 둘입니다.")).toBeInTheDocument();
    expect(screen.getByText("시험용 결과 문장 하나입니다.")).toBeInTheDocument();
    expect(screen.getByText("시험용 주의 문장입니다.")).toBeInTheDocument();
    expect(screen.queryByText(/이번 분석에는 적용하지 않았습니다/)).not.toBeInTheDocument();
    const headings = within(content()).getAllByRole("heading", { level: 4 }).map((node) => node.textContent);
    expect(headings).toEqual([
      "견준 방법",
      "상위 15% 면적에 들어온 유산의 비율",
      "상위 65% 면적에 들어온 유산의 비율",
      "채택 기준",
      "결과 해석",
      "주의할 점",
      "자료 출처와 이용 조건",
    ]);
    expect(screen.getByText("시험용 위성 임베딩")).toBeInTheDocument();
    expect(screen.getByText("Sample attribution line.")).toBeInTheDocument();
    expect(screen.getByText("이용 조건: TEST-1.0")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "배포 페이지" })).toHaveAttribute("href", "https://example.org/sample-embedding");
  });

  it("충족했으면 요약 줄이 바뀌고, 그래도 적용하지 않았다고 적는다", async () => {
    const value = makeEmbeddingResult();
    serve("available", answer({ adoption: { ...value.adoption, models: [{ key: "ring", met: true, reasons: [] }] } }));
    await open();
    await loaded();

    expect(await toggle()).toHaveTextContent("충족했지만 공식 지수에는 아직 쓰지 않습니다.");
    expect(await toggle()).not.toHaveTextContent("지수는 바꾸지 않았습니다");
    expect(screen.getByText("둘레 값: 충족함")).toBeInTheDocument();
    expect(screen.getByText("충족해도 이번 분석에는 적용하지 않았습니다.")).toBeInTheDocument();
  });

  it("지금 분석의 결과면 알림이 없다", async () => {
    serve("available");
    await open();
    await loaded();

    expect(screen.queryByText(/지금 분석이 아닌/)).not.toBeInTheDocument();
    expect(within(content()).queryByRole("note")).not.toBeInTheDocument();
  });

  it("다른 분석의 결과면 맨 위에 알린다", async () => {
    serve("available");
    await open("R1-another");
    await loaded();

    const notice = within(content()).getByRole("note");
    expect(notice).toHaveTextContent(`지금 분석이 아닌 ${SAME_ANALYSIS}로 비교한 결과입니다.`);
    expect(content().firstElementChild?.firstElementChild).toBe(notice);
  });

  it("1km 완충의 결과가 없으면 표와 라디오 대신 그렇다고 적고 나머지는 보인다", async () => {
    const value = makeEmbeddingResult();
    serve("available", answer({ by_buffer: value.by_buffer.filter((entry) => entry.buffer_m !== 1000) }));
    await open();

    expect(
      await screen.findByText("빼 놓은 유산에서 1km 안에 있는 유산까지 빼고 계산한 결과가 없어 표를 보일 수 없습니다."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(methodList()).toEqual(METHODS);
    expect(screen.getByText("시험용 결과 문장 하나입니다.")).toBeInTheDocument();
  });
});

describe("위성 임베딩 묶음: 두 언어", () => {
  it("영어 화면은 처음부터 영어이며 한글이 없다", async () => {
    setLanguage("en");
    const fetchMock = serve("available");
    render(<EmbeddingComparisonSection analysisId={SAME_ANALYSIS} />);
    await userEvent.click(await screen.findByRole("button", { name: /What if we used a pretrained satellite model\?/ }));
    await screen.findByRole("table", { name: "Share of heritage that fell in the top 15% of the area" });

    expect(requests(fetchMock)[0]![1]).toMatchObject({ headers: { "Accept-Language": "en" } });
    expect(await screen.findByRole("button", { name: /It did not meet the preset rule, so the index is unchanged\./ })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Full index" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Environment-only score" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 4, name: "Methods compared" })).toBeInTheDocument();
    expect(methodList()).toEqual([
      ["Current method (ratios by bin)", "Sample description of the current method."],
      ["Ring values", "Sample description of the ring values."],
      ["Own-cell values (for reference)", "Sample description of the own-cell values."],
    ]);
    expect(screen.getAllByRole("columnheader", { name: "Method" })).toHaveLength(2);
    expect(screen.getAllByRole("rowheader", { name: "Own-cell values (for reference)" })).toHaveLength(2);
    expect(screen.getByText("Ring values: Not met")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Distribution page" })).toBeInTheDocument();
    expect(screen.getByText("License: TEST-1.0")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/[가-힣ㄱ-ㅎㅏ-ㅣ]/);
  });

  it("펼친 채 언어를 바꾸면 서버의 글도 그 언어로 다시 받고, 고른 라디오는 그대로다", async () => {
    const fetchMock = serve("available");
    await open();
    await loaded();
    await userEvent.click(radio("환경 요소만"));

    act(() => setLanguage("en"));

    expect(await screen.findByText("Sample finding one.")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Environment-only score" })).toBeChecked();
    expect(methodList()[1]).toEqual(["Ring values", "Sample description of the ring values."]);
    expect(screen.getByRole("button", { name: /It did not meet the preset rule/ })).toHaveAttribute("aria-expanded", "true");
    const languages = requests(fetchMock).map(([, init]) => (init as RequestInit).headers as Record<string, string>);
    expect(languages.map((headers) => headers["Accept-Language"])).toEqual(["ko", "en"]);
    expect(document.body.textContent).not.toMatch(/[가-힣ㄱ-ㅎㅏ-ㅣ]/);
  });

  it("영어 화면에 남은 한국어 글은 lang=ko로 감싼다", async () => {
    setLanguage("en");
    const value = makeEmbeddingResult({}, "en");
    serve("available", () =>
      jsonResponse({ available: true, result: { ...value, findings: ["옮기지 못한 문장입니다."] } }),
    );
    render(<EmbeddingComparisonSection analysisId={SAME_ANALYSIS} />);
    await userEvent.click(await screen.findByRole("button", { name: /What if/ }));

    // 마침표는 한국어 덩어리 밖에 남는다.
    const sentence = await screen.findByText("옮기지 못한 문장입니다");
    expect(sentence.closest("[lang]")).toHaveAttribute("lang", "ko");
  });
});
