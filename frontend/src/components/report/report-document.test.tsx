import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mapColor } from "@/components/ui/fill";
import type { Meta, ZoneAnalysis } from "@/lib/api";
import { DEFAULT_OPACITY, REFERENCE_COLORS } from "@/lib/map/layer-specs";
import { PALETTES, rangeLabel } from "@/lib/metrics";
import { validationSentences } from "@/lib/report/content";
import { reportMessages } from "@/lib/report/messages";
import { DATA_STATUS_LABELS } from "@/lib/zone/messages";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { SQUARE } from "@/lib/zone/testing";
import { makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { ReportDocument, type MetaState } from "./report-document";
import type { MapPictureState } from "./use-map-picture";

const CREATED = "2026-12-22T05:00:00Z";

function reportInput(analysis: ZoneAnalysis = makeZoneAnalysis()): ZoneReportInput {
  return {
    zone: { name: "지금 이름", geometry: SQUARE },
    request: { name: "보낸 이름", geometry: SQUARE, conditions: { development_type: "housing" } },
    analysis,
  };
}

const ready = (meta: Meta = makeMeta()): MetaState => ({ status: "ready", meta });

const PICTURE = {
  status: "ready",
  src: "data:image/png;base64,AAAA",
  attribution: "OpenFreeMap © OpenMapTiles | 국가유산청",
  scale: { label: "200m", percent: 23.5 },
  basemapMissing: false,
  heritagePoints: false,
  boundary: false,
} satisfies MapPictureState;

function renderDocument(analysis?: ZoneAnalysis, meta: MetaState = ready(), picture: MapPictureState = PICTURE) {
  return render(<ReportDocument input={reportInput(analysis)} createdAt={CREATED} meta={meta} picture={picture} />);
}

/** 제목이 있는 묶음 하나 */
function section(heading: string) {
  const found = screen.getByRole("heading", { level: 2, name: heading }).closest("section");
  if (!found) throw new Error(`${heading} 묶음이 없습니다.`);
  return within(found);
}

const headings = () => screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
const running = (container: HTMLElement) => container.querySelector("thead")?.textContent ?? "";

const ORDER = [
  "대상 구역",
  "지도",
  "주의할 점",
  "조사 우선순위 의견",
  "위험도",
  "데이터 신뢰도",
  "예측 불확실성",
  "주변 500m와 비교",
  "유형별 결과",
  "지정유산",
  "개발 조건과 영향",
  "확인할 사항과 근거 법령",
  "사용한 자료와 출처",
  "한계와 검증 요약",
  "분석 정보",
  "작성자 의견",
];

describe("보고서 문서", () => {
  it("제목과 참고 자료 안내, 정해진 순서의 묶음이 있다", () => {
    renderDocument();

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("문화유산 사전 검토 보고서(초안)");
    expect(screen.getByText(reportMessages.intro)).toBeInTheDocument();
    expect(headings()).toEqual(ORDER);
  });

  it("쪽마다 되풀이되는 머리글에 문서 이름, 참고 자료 표시, 시뮬레이션 표시가 있다", () => {
    const { container } = renderDocument();

    expect(running(container)).toContain("문화유산 사전 검토 보고서(초안)");
    expect(running(container)).toContain("참고 자료, 법적 효력 없음");
    expect(running(container)).toContain(DATA_STATUS_LABELS.simulated);
    expect(running(container)).toMatch(/시뮬레이션/);
  });

  it("실제 자료면 자료 상태 표시를 붙이지 않는다", () => {
    const analysis = makeZoneAnalysis();
    analysis.analysis.data_status = "real";
    const meta = makeMeta();
    meta.analysis.data_status = "real";

    const { container } = renderDocument(analysis, ready(meta));

    expect(running(container)).toBe("문화유산 사전 검토 보고서(초안) · 참고 자료, 법적 효력 없음");
    expect(container).not.toHaveTextContent(/시뮬레이션|실험적 산출/);
  });

  it("지금 이름과 중심 좌표, 면적, 분석한 면적과 비율을 적는다", () => {
    renderDocument();
    const target = section("대상 구역");

    for (const text of ["지금 이름", "경도 129.30100, 위도 35.90100", "52,340㎡", "51,000㎡", "97.4%"]) {
      expect(target.getByText(text)).toBeInTheDocument();
    }
    expect(screen.queryByText("보낸 이름")).not.toBeInTheDocument();
  });

  it("경고와 권고는 서버의 문장 그대로다", () => {
    const analysis = makeZoneAnalysis();
    renderDocument(analysis);

    expect(section("주의할 점").getByText(analysis.warnings[0]!.message)).toBeInTheDocument();
    const opinion = section("조사 우선순위 의견");
    expect(opinion.getByText(analysis.recommendation.text)).toBeInTheDocument();
    for (const note of analysis.recommendation.notes) expect(opinion.getByText(note)).toBeInTheDocument();
    expect(opinion.getByText(reportMessages.recommendation.note)).toBeInTheDocument();
  });

  it("경고가 없으면 없다고 적는다", () => {
    renderDocument(makeZoneAnalysis({ warnings: [] }));

    expect(section("주의할 점").getByText(reportMessages.warnings.none)).toBeInTheDocument();
  });

  it("분석한 비율이 절반이 안 되면 의견의 제목이 '분석한 부분의 결과'다", () => {
    const zone = { ...makeZoneAnalysis().zone, area_m2: 100_000, analyzed_area_m2: 40_000, excluded_area_m2: 0, outside_area_m2: 60_000 };
    renderDocument(makeZoneAnalysis({ zone }));

    expect(section("분석한 부분의 결과").getByText("그린 구역 가운데 40.0%를 분석했습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "조사 우선순위 의견" })).not.toBeInTheDocument();
  });

  it("위험도, 신뢰도, 불확실성을 따로 적고 값을 글자로 적는다", () => {
    renderDocument();

    const risk = section("위험도");
    expect(risk.getByRole("table")).toHaveTextContent("낮음10,000㎡19.6%");
    expect(risk.getByText("93.4")).toBeInTheDocument();
    expect(risk.getByText("환경 유사도(지형 조건만) 평균 62.0 · 최고 88.1")).toBeInTheDocument();
    expect(section("데이터 신뢰도").getByText("51.0")).toBeInTheDocument();
    expect(section("예측 불확실성").getByText("22.0")).toBeInTheDocument();
  });

  it("알려진 유산에서 먼 구역은 '위험도' 절의 안내 문장 아래, 한 덩어리 안에 '근거 부족'을 적는다", () => {
    const warnings = [{ code: "far_from_known_sites", message: "가장 가까운 지정·보호구역이 3km보다 멉니다." }];
    renderDocument(makeZoneAnalysis({ warnings }));

    const risk = section("위험도");
    const tag = risk.getByText("근거 부족");
    const hint = risk.getByText("점수는 경주시 안의 순위(0–100)입니다.");
    expect(hint.compareDocumentPosition(tag) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(tag.closest(".report-keep")).toContainElement(hint);
    expect(screen.getAllByText("근거 부족")).toHaveLength(1);
  });

  it("그런 경고가 없는 구역의 보고서에는 '근거 부족'이 없다", () => {
    renderDocument();

    expect(screen.queryByText("근거 부족")).not.toBeInTheDocument();
  });

  it("지표 묶음의 안내, 막대, 표, 값은 쪽 사이에서 갈리지 않게 제목 아래 한 덩어리로 둔다", () => {
    renderDocument();

    for (const heading of ["위험도", "데이터 신뢰도", "예측 불확실성"]) {
      const [title, body, ...rest] = [...screen.getByRole("heading", { level: 2, name: heading }).closest("section")!.children];
      expect(title).toHaveTextContent(heading);
      expect(body).toHaveClass("report-keep");
      expect(rest).toEqual([]);
    }
  });

  it("주변에 분석할 육지가 없으면 그렇게 적는다", () => {
    const surroundings = {
      buffer_m: 500,
      area_m2: 0,
      risk: null,
      environment: null,
      types: null,
      confidence: null,
      uncertainty: null,
    };
    renderDocument(makeZoneAnalysis({ surroundings }));

    const around = section("주변 500m와 비교");
    expect(around.getByText("둘레에 분석할 육지가 없습니다.")).toBeInTheDocument();
    expect(around.queryByRole("table")).not.toBeInTheDocument();
  });

  it("지정유산의 이름, 종목, 거리나 겹친 면적을 적는다", () => {
    renderDocument();
    const heritage = section("지정유산");

    expect(heritage.getByText("겹친 면적 120㎡")).toBeInTheDocument();
    expect(heritage.getByText("230m")).toBeInTheDocument();
    expect(heritage.getAllByText("시험용 유산 1")).toHaveLength(2);
    expect(heritage.getByText("보물 · 보호구역 · 불교유산 · 통일신라")).toBeInTheDocument();
  });

  it("입력한 개발 조건과 영향을 적는다", () => {
    renderDocument();
    const impact = section("개발 조건과 영향");

    for (const text of ["12,000㎡", "3,000㎡", "15층", "2층", "8m", "15,000㎡", "120,000㎥"]) {
      expect(impact.getByText(text)).toBeInTheDocument();
    }
  });

  it("확인할 사항의 법령 링크 주소를 글자로도 적고 확인한 날짜를 적는다", () => {
    const analysis = makeZoneAnalysis();
    renderDocument(analysis);
    const checks = section("확인할 사항과 근거 법령");

    const [link] = checks.getAllByRole("link", { name: "시험용 법령 조항" });
    expect(link).toHaveAttribute("href", "https://example.org/law");
    expect(checks.getAllByText("https://example.org/law")).toHaveLength(analysis.checks.length);
    expect(checks.getByText("법령 확인일 2026. 12. 20.")).toBeInTheDocument();
    expect(checks.getByText("확인 필요")).toBeInTheDocument();
  });

  it("필수 고지 문구는 분석 정보의 원문 그대로다", () => {
    const notice = "출처: 시험 기관 (2026), 「시험 자료」 — CC BY 4.0 & \"원문\"";
    const meta = makeMeta({
      sources: [
        { dataset_id: "test_dem", title: "시험용 표고", attribution: [notice], retrieved_at: "2026-12-20T07:00:00Z" },
        { dataset_id: "test_other", title: "시험용 자료", attribution: [], retrieved_at: null },
      ],
    });
    renderDocument(undefined, ready(meta));
    const sources = section("사용한 자료와 출처");

    expect(sources.getByText(notice)).toBeInTheDocument();
    expect(sources.getByText("수집 2026. 12. 20.")).toBeInTheDocument();
    expect(sources.getByText("수집 기록 없음")).toBeInTheDocument();
  });

  it("한계는 서버의 문장이고, 검증 요약은 분석 정보의 수치다", () => {
    const meta = makeMeta();
    renderDocument(undefined, ready(meta));
    const limits = section("한계와 검증 요약");

    expect(limits.getByText("시험용 한계 문장입니다.")).toBeInTheDocument();
    for (const sentence of validationSentences(meta.validation!)) {
      expect(limits.getByText(sentence)).toBeInTheDocument();
    }
  });

  it("검증 요약은 비교 문장끼리 갈려 읽히지 않게 한 덩어리로 둔다", () => {
    const meta = makeMeta();
    renderDocument(undefined, ready(meta));
    const limits = section("한계와 검증 요약");

    const sentences = validationSentences(meta.validation!).map((sentence) => limits.getByText(sentence));
    const block = limits.getByRole("heading", { level: 3, name: reportMessages.limits.summary }).closest(".report-keep");
    expect(block).not.toBeNull();
    for (const sentence of sentences) expect(block).toContainElement(sentence);
  });

  it("검증을 하지 않은 분석이면 그렇게 적는다", () => {
    renderDocument(undefined, ready(makeMeta({ validation: null })));

    expect(section("한계와 검증 요약").getByText(reportMessages.limits.notDone)).toBeInTheDocument();
  });

  it("분석 정보를 받지 못하면 그렇게 적고 나머지는 보인다", () => {
    renderDocument(undefined, { status: "failed" });

    expect(section("사용한 자료와 출처").getByText(reportMessages.sources.unavailable)).toBeInTheDocument();
    expect(section("사용한 자료와 출처").getByText("분석에 쓴 자료 번호: test_dem, test_other")).toBeInTheDocument();
    expect(section("한계와 검증 요약").getByText(reportMessages.limits.unavailable)).toBeInTheDocument();
    expect(section("한계와 검증 요약").getByText("시험용 한계 문장입니다.")).toBeInTheDocument();
    expect(headings()).toEqual(ORDER);
    expect(screen.queryByText(reportMessages.previousAnalysis)).not.toBeInTheDocument();
  });

  it("분석 정보를 받는 동안에는 불러오는 중이라고 적는다", () => {
    renderDocument(undefined, { status: "loading" });

    expect(section("사용한 자료와 출처").getByText(reportMessages.sources.loading)).toBeInTheDocument();
    expect(section("한계와 검증 요약").getByText(reportMessages.limits.loading)).toBeInTheDocument();
  });

  it("지금 서버의 분석 ID가 다르면 이전 분석이라고 적고, 출처와 검증이 지금 것임을 알린다", () => {
    const meta = makeMeta();
    meta.analysis.analysis_id = "R1-ffffffffff";
    renderDocument(undefined, ready(meta));

    expect(screen.getByText(reportMessages.previousAnalysis)).toBeInTheDocument();
    expect(section("사용한 자료와 출처").getByText(reportMessages.currentAnalysisNote)).toBeInTheDocument();
    expect(section("한계와 검증 요약").getByText(reportMessages.currentAnalysisNote)).toBeInTheDocument();
  });

  it("같은 분석이면 이전 분석이라고 적지 않는다", () => {
    renderDocument();

    expect(screen.queryByText(reportMessages.previousAnalysis)).not.toBeInTheDocument();
    expect(screen.queryByText(reportMessages.currentAnalysisNote)).not.toBeInTheDocument();
  });

  it("분석 ID, 모델 버전, 데이터 상태, 분석 시각, 만든 시각을 적는다", () => {
    renderDocument();
    const info = section("분석 정보");

    for (const text of ["R1-0000000000", "risk-1.0", DATA_STATUS_LABELS.simulated, "2026. 12. 26. 12:00", "2026. 12. 22. 14:00"]) {
      expect(info.getByText(text)).toBeInTheDocument();
    }
  });

  it("작성자 의견 칸은 저장하지 않고, 비우면 인쇄할 때 빈 줄이 나온다", () => {
    window.localStorage.clear();
    const { container } = renderDocument();
    const field = section("작성자 의견").getByRole("textbox", { name: reportMessages.note.label });
    const printed = () => container.querySelector('[data-part="note-print"]');

    expect(printed()?.querySelectorAll('[data-part="blank-line"]').length).toBeGreaterThanOrEqual(4);

    fireEvent.change(field, { target: { value: "현장 확인 일정을 잡을 것\n둘째 줄" } });

    expect(printed()?.textContent).toBe("현장 확인 일정을 잡을 것\n둘째 줄");
    expect(printed()?.querySelector('[data-part="blank-line"]')).toBeNull();
    expect(window.localStorage.length).toBe(0);
  });
});

/** jsdom은 색을 rgb()로 바꿔 적는다. */
function rgb(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((start) => Number.parseInt(hex.slice(start, start + 2), 16));
  return `rgb(${r}, ${g}, ${b})`;
}

describe("지도 그림", () => {
  const words = reportMessages.map;
  const picture = () => section("지도");
  const keyItems = () =>
    within(picture().getByRole("list", { name: words.legend }))
      .getAllByRole("listitem")
      .map((item) => item.textContent);
  const riskItems = () => {
    const risk = makeMeta().metrics[0]!.classes;
    return [...risk].reverse().map((item) => `${item.label}${rangeLabel(item, risk)}`);
  };

  it("그림과 대체 글, 기호, 축척 막대, 북쪽, 지도 출처를 싣는다", () => {
    renderDocument();

    const image = picture().getByRole("img", { name: words.alt(false) });
    expect(image).toHaveAttribute("src", PICTURE.src);
    expect(image).toHaveAttribute("width", "680");
    expect(image).toHaveAttribute("height", "440");
    // 시 경계가 보이지 않는 그림에는 경계와 시 밖의 설명을 적지 않는다.
    expect(keyItems()).toEqual([...riskItems(), "분석하지 않음(수면)", "지정구역", "보호구역", "분석 구역"]);
    expect(words.alt(false)).not.toContain("경주시 경계");
    expect(picture().getByText("200m").previousElementSibling).toHaveStyle({ width: "23.5%" });
    // 화면 낭독기에는 길이만이 아니라 축척이라는 것도 읽힌다.
    expect(picture().getByText("200m")).toHaveTextContent("축척 200m");
    expect(picture().getByText("위쪽이 북쪽입니다")).toBeInTheDocument();
    expect(picture().getByText("지도 출처: OpenFreeMap © OpenMapTiles | 국가유산청")).toBeInTheDocument();
    expect(picture().queryByText(words.basemapMissing)).not.toBeInTheDocument();
    expect(picture().queryByText(reportMessages.currentAnalysisNote)).not.toBeInTheDocument();
  });

  it("지정·보호구역의 위치 점이 그려진 그림에는 그 기호도 적는다", () => {
    renderDocument(undefined, ready(), { ...PICTURE, heritagePoints: true });

    const items = within(picture().getByRole("list", { name: words.legend })).getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toContain("지정·보호구역 위치");
  });

  it("시 경계가 보이는 그림에는 경계선 기호와 시 밖은 색이 없다는 설명을 함께 적는다", () => {
    renderDocument(undefined, ready(), { ...PICTURE, boundary: true });

    expect(keyItems()).toEqual([
      ...riskItems(),
      "분석하지 않음(수면)",
      "경주시 경계",
      "색 없음: 분석 범위(경주시) 밖",
      "지정구역",
      "보호구역",
      "분석 구역",
    ]);
    expect(words.alt(true)).toContain("경주시 경계");
    expect(picture().getByRole("img", { name: words.alt(true) })).toBeInTheDocument();
    const boundary = picture().getByText("경주시 경계").previousElementSibling!;
    expect(boundary.querySelector("path")).toHaveAttribute("stroke", REFERENCE_COLORS.boundary);
  });

  it("위험도 색 칸은 그림의 지도에 보이는 색이다", () => {
    renderDocument();

    const swatches = [...picture().getByRole("list", { name: words.legend }).querySelectorAll<HTMLElement>("li > span[aria-hidden]")];
    expect(swatches.map((swatch) => swatch.style.backgroundColor)).toEqual(
      [...PALETTES.risk].reverse().map((color) => rgb(mapColor(color, DEFAULT_OPACITY))),
    );
  });

  it("분석 구역 기호는 지도처럼 흰 테두리 7px 위의 청록 3.5px 선이고 안쪽을 칠하지 않는다", () => {
    renderDocument();

    const shapes = [...picture().getByText("분석 구역").previousElementSibling!.querySelectorAll("rect")];
    expect(shapes.map((shape) => [shape.getAttribute("stroke"), shape.getAttribute("stroke-width")])).toEqual([
      [REFERENCE_COLORS.casing, "7"],
      [REFERENCE_COLORS.selection, "3.5"],
    ]);
    for (const shape of shapes) expect(shape).toHaveAttribute("fill", "none");
  });

  it("인쇄할 때 줄여 싣는 너비를 그림과 축척 막대의 줄에 함께 건다", () => {
    renderDocument();

    expect(picture().getByRole("img", { name: words.alt(false) })).toHaveClass("report-map-width");
    expect(picture().getByText("200m").parentElement).toHaveClass("report-map-width");
  });

  it("대체 글에는 좌표를 넣지 않는다", () => {
    renderDocument();

    expect(picture().getByRole("img").getAttribute("alt")).not.toMatch(/\d{2,}\.\d/);
  });

  it("배경지도를 받지 못한 그림에는 그렇게 적는다", () => {
    renderDocument(undefined, ready(), { ...PICTURE, basemapMissing: true });

    expect(picture().getByText(words.basemapMissing)).toBeInTheDocument();
    expect(picture().getByRole("img")).toBeInTheDocument();
  });

  it("지금 서버의 분석 ID가 다르면 그림 위에 지금 서버의 분석 기준이라고 적는다", () => {
    const meta = makeMeta();
    meta.analysis.analysis_id = "R1-ffffffffff";
    renderDocument(undefined, ready(meta));

    const note = picture().getByText(reportMessages.currentAnalysisNote);
    const image = picture().getByRole("img");
    expect(note.compareDocumentPosition(image) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("그림을 만드는 동안에는 그렇게 적는다", () => {
    renderDocument(undefined, ready(), { status: "pending" });

    expect(picture().getByText(words.preparing)).toBeInTheDocument();
    expect(picture().queryByRole("img")).not.toBeInTheDocument();
  });

  it.each(["layers", "webgl", "timeout", "load"] as const)("그림을 만들지 못하면(%s) 이유를 적고 그림을 넣지 않는다", (reason) => {
    renderDocument(undefined, ready(), { status: "failed", reason });

    expect(picture().getByText(`${words.unavailable} ${words.reasons[reason]}`)).toBeInTheDocument();
    expect(picture().queryByRole("img")).not.toBeInTheDocument();
    expect(picture().queryByRole("list")).not.toBeInTheDocument();
  });

  it("분석 정보를 받지 못하면 지도를 그릴 수 없다고 적는다", () => {
    renderDocument(undefined, { status: "failed" }, { status: "failed", reason: "meta" });

    expect(picture().getByText(words.reasons.meta)).toBeInTheDocument();
    expect(picture().queryByRole("img")).not.toBeInTheDocument();
  });
});
