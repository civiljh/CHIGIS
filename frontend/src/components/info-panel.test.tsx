import "@/test-utils/trailing-slash";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InfoPanel } from "@/components/info-panel";
import type { AddressSummary } from "@/lib/api/address-summary";
import type { FeatureStatus } from "@/lib/api/features";
import { resetFeatures } from "@/lib/features/use-feature";
import { setLanguage } from "@/lib/i18n/language";
import { formatDate } from "@/lib/format";
import { initialHistoryState, useHistoryStore } from "@/lib/histmap/store";
import { makeHistoryMap } from "@/lib/histmap/testing";
import { resetAddressSummary } from "@/lib/info/address-load";
import { INFO_GROUPS, initialInfoState, useInfoStore } from "@/lib/info/store";
import { makeAddressSummary } from "@/lib/info/testing";
import { DEFAULT_BASEMAP_STYLE_URL } from "@/lib/map/basemap-style";
import { messages } from "@/lib/messages";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeMeta } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const ADDRESSES = "/api/v1/addresses";
const noAddresses = () => jsonResponse({ available: false, result: null });
const withAddresses = (result = makeAddressSummary()) => () => jsonResponse({ available: true, result });

const serve = ({
  georef = "missing",
  graph = "missing",
  oldmap = "missing",
  addresses = noAddresses,
}: { georef?: FeatureStatus; graph?: FeatureStatus; oldmap?: FeatureStatus; addresses?: () => Response } = {}) =>
  stubFetch({
    "/api/v1/features": () => jsonResponse({ georef, graph, oldmap, embedding: "missing" }),
    [ADDRESSES]: addresses,
  });

beforeEach(() => {
  useMapStore.setState(initialMapState);
  useInfoStore.setState(initialInfoState);
  useHistoryStore.setState(initialHistoryState);
  resetAddressSummary();
  resetFeatures();
  serve();
});

function renderPanel(props: Partial<React.ComponentProps<typeof InfoPanel>> = {}) {
  const onClose = vi.fn();
  const view = render(<InfoPanel open explicit={false} onClose={onClose} {...props} />);
  return { onClose, ...view };
}

const ready = (meta = makeMeta()) => useMapStore.setState({ metaState: { status: "ready", meta } });
const historyReady = (map = makeHistoryMap()) => useHistoryStore.setState({ load: { status: "ready", map } });
/** 모든 묶음을 편다. 접힌 묶음 안의 것은 화면 낭독기와 역할 조회에 잡히지 않는다. */
const openAll = () =>
  act(() => useInfoStore.setState({ open: { guide: true, cautions: true, limits: true, map: true, sources: true } }));

const panel = () => screen.getByRole("complementary", { name: "정보" });
const GROUPS = { 안내: "guide", 유의사항: "cautions", 한계점: "limits", "지도 정보": "map", "자료 출처": "sources" } as const;
type GroupName = keyof typeof GROUPS;
/** 묶음(h3)의 내용. 접혀 있어도 찾는다(접힌 요소는 역할 조회에서 이름이 없다). */
const group = (name: GroupName) => document.getElementById(`info-${GROUPS[name]}-content`) as HTMLElement;
const toggle = (name: GroupName) => within(panel()).getByRole("button", { name });
const titles = (elements: HTMLElement[]) => elements.map((node) => node.textContent?.trim());
const itemHeadings = (name: GroupName) => titles(within(group(name)).queryAllByRole("heading", { level: 4, hidden: true }));
/** 항목(h4)의 내용을 담은 상자 */
const item = (name: GroupName, title: string) =>
  within(group(name)).getByRole("heading", { level: 4, name: title, hidden: true }).parentElement as HTMLElement;

/**
 * 항목을 모두 옮겨 적는다. 지금 있는 문장이 새 화면에서 빠지지 않게 옮기기 전(2026-12-24)의 문장을 그대로 둔다.
 * 2026-12-31에 문구를 고친 문장(유의사항 둘째, 세 지표의 설명)만 새 문장이다.
 */
const MOVED_SENTENCES = [
  "경주시에서 개발 사업을 검토할 때, 땅속 문화유산을 먼저 살펴봐야 할 곳이 어디인지 가늠하도록 돕는 지도입니다.",
  "위치별 위험도와 그 근거를 조사 우선순위를 정하는 참고 자료로 보여 줍니다.",
  "유적이 있는 위치를 확정하지 않습니다.",
  "인허가, 보존, 법적 판단을 하지 않습니다. 위험도 점수는 법적 판정이나 발굴 허가를 대신하지 않으며, 최종 판단은 관계 기관과 전문가가 합니다.",
  "위험도는 경주시 안에서 비교한 상대 지수입니다. 발견 확률이나 정확도가 아닙니다.",
  "점수가 낮아도 유적이 없다는 뜻이 아닙니다. 아직 조사하지 않았거나 근거 자료가 부족한 곳일 수 있습니다.",
  "격자 100m는 계산 단위입니다. 위치가 100m 안에서 정확하다는 뜻이 아닙니다.",
  "세 지표는 서로 다른 값이며 하나로 합치지 않습니다.",
  "경주시 안에서 비교한 조사 우선순위 점수입니다. 유형마다 알려진 유산과의 가까움, 지형이 닮은 정도 등을 순위로 바꿔 평균하고, 네 유형의 점수를 유산 수에 따라 가중 평균한 뒤 다시 순위(0–100)로 바꿉니다. 발견 확률이 아닙니다.",
  "그 위치에 쓴 입력 자료가 얼마나 갖춰지고 충실한지 나타냅니다. 위험도가 맞는지를 나타내는 값이 아닙니다. 위험도와 따로 계산하지만, 알려진 유산에서 멀수록 비교할 근거가 적어 낮아집니다.",
  "계산 가정(요소의 비중, 거리 기준, 유산 표본)을 조금씩 바꿔 여러 번 계산했을 때 점수가 흔들리는 폭입니다. 가정에 대한 민감도일 뿐이며, 빠진 자료, 위치 오차, 계산 방식 자체의 선택에서 오는 불확실성은 담지 않습니다.",
  "분석 결과의 한계",
  "분석에 쓴 자료",
  "배경지도",
  "OpenFreeMap 일반 지도(Positron 스타일)",
  "위치를 가늠하는 화면 표시용입니다. 분석에는 쓰지 않습니다.",
  "화면 표시 EPSG:3857",
  "실제 지도 데이터(OpenStreetMap 기반)입니다. 가상 데이터가 아닙니다.",
  "지도를 볼 때마다 서버에서 받으며 저장하지 않습니다.",
  "무료이며 API 키가 필요 없습니다. 서버 사정으로 끊길 수 있어, 끊기면 단색 배경으로 바꿉니다.",
  "자료 품질과 이용 조건 자세히 보기",
];

/** 옮기기 전 `lead*` 네 문장: 배경지도와 분석 정보의 상태마다 하나 */
const LEADS = [
  [{ basemap: "standard", meta: false }, "지금 화면에서 쓰는 데이터는 배경지도 하나입니다."],
  [{ basemap: "standard", meta: true }, "지금 화면에서는 배경지도와 분석 자료를 씁니다."],
  [{ basemap: "none", meta: true }, "배경 없음을 골라 지금은 분석 자료만 씁니다. 일반 지도를 고르면 배경지도를 함께 씁니다."],
  [{ basemap: "none", meta: false }, "배경 없음을 골라 지금은 쓰는 데이터가 없습니다. 일반 지도를 고르면 아래 지도를 씁니다."],
] as const;

describe("정보 패널", () => {
  it("제목이 '정보'인 보조 영역이고 다섯 묶음이 차례대로 있으며 처음에는 '안내'만 펴 있다", () => {
    renderPanel();

    expect(panel()).toHaveAttribute("id", "panel-info");
    const headings = titles(within(panel()).getAllByRole("heading", { level: 3 }));
    expect(headings).toEqual(["안내", "유의사항", "한계점", "지도 정보", "자료 출처"]);
    expect(headings.map((name) => toggle(name as GroupName).getAttribute("aria-expanded"))).toEqual([
      "true",
      "false",
      "false",
      "false",
      "false",
    ]);
  });

  it("묶음은 따로 펴고 접으며, 패널을 닫았다 열어도 그대로다", async () => {
    const user = userEvent.setup();
    const view = renderPanel();

    await user.click(toggle("안내"));
    await user.click(toggle("유의사항"));
    view.rerender(<InfoPanel open={false} explicit onClose={() => undefined} />);
    view.rerender(<InfoPanel open explicit onClose={() => undefined} />);

    expect(toggle("안내")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("유의사항")).toHaveAttribute("aria-expanded", "true");
    expect(group("유의사항")).toBeVisible();
    expect(group("안내")).not.toBeVisible();

    view.unmount();
    renderPanel();
    expect(toggle("유의사항")).toHaveAttribute("aria-expanded", "true");
  });

  it("'안내'는 하는 일, 쓰는 방법, 세 가지 지표, 용어, 더 살펴보기 차례다", () => {
    renderPanel();

    expect(itemHeadings("안내")).toEqual(["CHIGIS가 하는 일", "쓰는 방법", "세 가지 지표", "용어", "더 살펴보기"]);
    expect(within(item("안내", "쓰는 방법")).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "지도를 누르면 그 자리(100m 격자)의 위험도와 근거를 봅니다.",
      "지도 왼쪽 위에 도로명주소, 지번, 건물 이름을 적으면 그 자리로 갑니다.",
      "‘개발 구역’에서 구역을 그리거나 주소로 만들고, 조건을 넣어 분석합니다.",
      "분석한 구역은 보고서로 인쇄하거나 PDF로 저장합니다.",
      "‘레이어’에서 지표, 참고 자료, 과거 지도를 켜고 끕니다.",
    ]);
    const more = within(item("안내", "더 살펴보기")).getAllByRole("link");
    expect(more.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["개발 대안 비교", "/alternatives/"],
      ["자료 품질과 이용 조건", "/quality/"],
    ]);
  });

  it("'유의사항'은 하지 않는 일 다섯 문장 뒤에 네 문장을 차례로 적는다", () => {
    renderPanel();

    const sentences = within(group("유의사항"))
      .getAllByRole("listitem", { hidden: true })
      .map((li) => li.textContent);
    expect(sentences).toEqual([
      ...messages.info.limits.items,
      "개발 계획을 정하기 전에 관할 기관과 협의하세요. 여기 나오는 확인할 사항은 관련 법령을 안내하는 참고 자료입니다.",
      "그린 구역은 지울 때까지 이 브라우저에만 남습니다. 분석할 때 모양과 조건을 서버로 보내지만 서버는 저장하지 않습니다. 가져온 GeoJSON 파일은 이 브라우저에서만 읽습니다.",
      "적은 주소는 저장하지 않으며 이 서비스의 서버 안에서만 찾습니다. 고른 주소를 구역 이름으로 쓰면 그 이름은 구역과 함께 이 브라우저에 남습니다.",
      "일반 배경지도를 켜면 보고 있는 지역의 지도 조각을 OpenFreeMap에서 받습니다. ‘배경 없음’을 고르면 받지 않습니다.",
    ]);
    expect(screen.getByText(/유적이 있는 위치를 확정하지 않습니다/)).toBeInTheDocument();
    expect(screen.getByText(/인허가, 보존, 법적 판단을 하지 않습니다/)).toBeInTheDocument();
    expect(screen.getByText(/발견 확률이나 정확도가 아닙니다/)).toBeInTheDocument();
    expect(screen.getByText(/점수가 낮아도 유적이 없다는 뜻이 아닙니다/)).toBeInTheDocument();
  });

  it("옮기기 전에 있던 문장이 하나도 빠지지 않는다", () => {
    ready();
    historyReady();
    renderPanel();
    openAll();

    const text = panel().textContent ?? "";
    for (const sentence of MOVED_SENTENCES) expect(text, sentence).toContain(sentence);
  });

  it.each(LEADS)("배경지도 %o: 쓰는 데이터를 알리는 문장을 '자료 출처' 맨 위에 둔다", (state, sentence) => {
    useMapStore.setState({ basemap: state.basemap });
    if (state.meta) ready();
    renderPanel();

    expect(group("자료 출처").firstElementChild).toHaveTextContent(sentence);
    for (const [, other] of LEADS) {
      if (other !== sentence) expect(screen.queryByText(other)).not.toBeInTheDocument();
    }
  });

  it("'CHIGIS가 하는 일'의 첫 줄에 실험 단계라고 적는다", () => {
    renderPanel();

    expect(item("안내", "CHIGIS가 하는 일").querySelector("h4 + p")).toHaveTextContent("실험 단계 · 공개 시연 · 연구용 시제품");
  });

  it("환경 유사도는 세 지표의 목록 밖의 한 단락이고 위험도의 한 요소라고 적는다", () => {
    renderPanel();

    const metrics = item("안내", "세 가지 지표");
    expect([...metrics.querySelectorAll("dt")].map((term) => term.textContent)).toEqual(["위험도", "데이터 신뢰도", "예측 불확실성"]);
    const name = within(metrics).getByText("환경 유사도(위험도의 한 요소)");
    expect(name.closest("dl")).toBeNull();
    expect(name.parentElement).toHaveTextContent(
      "표고, 경사, 주변 저지대와의 높이 차, 하천까지의 거리가 지정유산이 있는 곳과 얼마나 닮았는지 본 순위입니다. 고분·묘, 불교유산, 생활·생산·기타 유형과 비교합니다. 성곽·관아는 유산이 적어 비교하지 않습니다.",
    );
  });

  it("용어를 정의 목록으로 적고, 한국어 화면에는 영어 용어가 비공식이라는 줄이 없다", () => {
    renderPanel();

    const terms = item("안내", "용어");
    expect([...terms.querySelectorAll("dt")].map((term) => term.textContent)).toEqual([
      "지정구역",
      "보호구역",
      "국보·보물·사적",
      "역사문화환경 보존지역",
      "영향진단",
      "매장유산 유존지역",
      "지표조사·발굴조사",
    ]);
    expect(terms.querySelectorAll("dl > div > dd")).toHaveLength(7);
    expect(terms).toHaveTextContent("2025년 2월 14일에 시행된 국가유산영향진단법에 따릅니다.");
    expect(terms).not.toHaveTextContent("unofficial");
  });

  it("영어 화면의 용어는 뒤에 한국어 원래 말을 lang=ko로 붙이고, 비공식이라고 적는다", () => {
    setLanguage("en");
    renderPanel();

    const terms = within(group("안내" as GroupName)).getByRole("heading", { level: 4, name: "Terms", hidden: true }).parentElement!;
    const originals = [...terms.querySelectorAll('dt [lang="ko"]')].map((node) => node.textContent);
    expect(originals).toEqual([
      "지정구역",
      "보호구역",
      "국보·보물·사적",
      "역사문화환경 보존지역",
      "영향진단",
      "매장유산 유존지역",
      "지표조사·발굴조사",
    ]);
    expect(terms.querySelector("dt")).toHaveTextContent("Designated area (지정구역)");
    expect(terms).toHaveTextContent("The English terms are unofficial.");
  });

  it("위험도·데이터 신뢰도·예측 불확실성을 서로 다른 지표로 설명한다", () => {
    renderPanel();

    const terms = screen.getAllByText(/./, { selector: "dt" }).map((t) => t.textContent);
    expect(terms).toContain("위험도");
    expect(terms).toContain("데이터 신뢰도");
    expect(terms).toContain("예측 불확실성");
    expect(screen.getByText("세 지표는 서로 다른 값이며 하나로 합치지 않습니다.")).toBeInTheDocument();
  });

  it("지금 쓰는 데이터는 배경지도 하나이고, 출처 표기와 좌표계와 데이터 상태를 적는다", () => {
    renderPanel();

    expect(screen.getByText("지금 화면에서 쓰는 데이터는 배경지도 하나입니다.")).toBeInTheDocument();
    const dataTerms = ["이름", "제공", "출처 표기", "용도", "좌표계", "데이터 상태", "수집", "이용 조건"];
    for (const term of dataTerms) {
      expect(within(item("지도 정보", "배경지도")).getByText(term, { selector: "dt" })).toBeInTheDocument();
    }
    expect(screen.getByText("화면 표시 EPSG:3857")).toBeInTheDocument();
    expect(screen.getByText(/실제 지도 데이터\(OpenStreetMap 기반\)입니다\. 가상 데이터가 아닙니다\./)).toBeInTheDocument();
  });

  it("기본 배경지도의 출처 표기를 링크로 보인다. 표는 '지도 정보'에, 한 줄은 '자료 출처'에 있다", () => {
    renderPanel();
    openAll();

    const table = item("지도 정보", "배경지도");
    const credit = within(table).getByText("출처 표기", { selector: "dt" }).nextElementSibling as HTMLElement;
    const line = item("자료 출처", "배경지도");
    for (const place of [credit, line]) {
      expect(place).toHaveTextContent("OpenFreeMap © OpenMapTiles Data from OpenStreetMap");
      expect(within(place).getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
        ["© OpenMapTiles", "https://openmaptiles.org"],
        ["OpenStreetMap", "https://www.openstreetmap.org/copyright"],
      ]);
    }
    expect(within(table).getByRole("link", { name: "OpenFreeMap" })).toHaveAttribute("href", "https://openfreemap.org");
    // 바깥 사이트만 새 탭에서 연다. 안의 화면은 같은 창이다.
    const links = within(panel()).getAllByRole("link");
    const outside = links.filter((link) => !link.getAttribute("href")!.startsWith("/"));
    expect(outside.length).toBeGreaterThan(0);
    expect(outside.length).toBeLessThan(links.length);
    for (const link of outside) {
      expect(link).toHaveAttribute("target", "_blank");
      expect(link.getAttribute("rel")).toContain("noopener");
      expect(link.getAttribute("rel")).toContain("noreferrer");
    }
    for (const link of links.filter((item) => !outside.includes(item))) expect(link).not.toHaveAttribute("target");
  });

  it.each([
    ["분석 정보를 받기 전", undefined],
    ["분석 정보를 받은 뒤", makeMeta()],
  ])("'자료 출처' 끝에 자료 품질 화면을 같은 창에서 여는 링크가 있다(%s)", (_, meta) => {
    if (meta) ready(meta);
    renderPanel();
    openAll();

    const link = within(group("자료 출처")).getByRole("link", { name: "자료 품질과 이용 조건 자세히 보기" });
    expect(link).toHaveAttribute("href", "/quality/");
    expect(link).not.toHaveAttribute("target");
    expect(group("자료 출처").lastElementChild).toContainElement(link);
  });

  it("배경지도 스타일 주소를 바꿔 쓰면 제공처를 단정하지 않는다", () => {
    renderPanel({ styleUrl: "https://styles.example.test/custom.json" });
    openAll();

    expect(screen.getByText("설정에서 지정한 배경지도 스타일")).toBeInTheDocument();
    expect(screen.getAllByText("지도 오른쪽 아래에 표시됩니다.")).toHaveLength(2);
    expect(within(panel()).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
      "/alternatives/",
      "/quality/",
      "/quality/",
    ]);
    expect(screen.queryByText(/OpenFreeMap/)).not.toBeInTheDocument();
    expect(screen.getByText(/지도 조각을 배경지도 제공처에서 받습니다\./)).toBeInTheDocument();
  });

  it("기본 주소를 그대로 쓰면 기본 배경지도로 설명한다", () => {
    renderPanel({ styleUrl: DEFAULT_BASEMAP_STYLE_URL });

    expect(screen.getByText(/OpenFreeMap 일반 지도/)).toBeInTheDocument();
  });

  it("배경 없음을 고르면 지금 쓰는 데이터가 없다고 알린다", () => {
    useMapStore.setState({ basemap: "none" });

    renderPanel();

    expect(screen.getByText(messages.info.data.leadNone)).toBeInTheDocument();
    expect(screen.queryByText(messages.info.data.lead)).not.toBeInTheDocument();
  });

  it("아직 화면에 쓰지 않는 분석 데이터는 나열하지 않는다", () => {
    renderPanel();

    // 용어 설명의 '발굴조사'와 유의사항의 '발굴 허가'는 자료를 나열한 것이 아니다(2026-12-31에 더한 문구).
    const text = (panel().textContent ?? "").replaceAll("발굴조사", "").replaceAll("발굴 허가", "");
    for (const unused of ["문화재", "발굴", "지적도", "고도", "DEM", "토지이용", "합성"]) {
      expect(text).not.toContain(unused);
    }
  });

  it("닫기 버튼이 onClose를 부른다", async () => {
    const user = userEvent.setup();
    const { onClose } = renderPanel();

    await user.click(screen.getByRole("button", { name: "닫기" }));

    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("닫혀 있으면 화면에서 빠진다", () => {
    renderPanel({ open: false });

    expect(screen.queryByRole("complementary", { name: "정보" })).not.toBeInTheDocument();
  });
});

describe("분석 정보가 없을 때", () => {
  it.each([
    ["받는 중", { status: "loading" } as const],
    ["받지 못함", { status: "error", kind: "network", message: "연결할 수 없습니다." } as const],
  ])("%s: 분석 정보에서 오는 항목만 빼고, '한계점'은 비어 보이지 않게 알린다", (_, metaState) => {
    useMapStore.setState({ metaState });
    renderPanel();

    expect(group("한계점")).toHaveTextContent("분석 정보를 받으면 분석 결과의 한계도 함께 보여 드립니다.");
    expect(itemHeadings("한계점")).toEqual([]);
    expect(itemHeadings("지도 정보")).toEqual(["배경지도"]);
    expect(itemHeadings("자료 출처")).toEqual(["배경지도"]);
    expect(itemHeadings("안내")).toHaveLength(5);
  });
});

describe("분석 정보를 받은 정보 패널", () => {
  it("'한계점'은 분석 결과의 한계, 넣지 못한 자료, 검증, 모델 비교 차례다", () => {
    ready();
    renderPanel();

    expect(itemHeadings("한계점")).toEqual([
      "분석 결과의 한계",
      "넣지 못한 자료",
      "얼마나 맞는지 확인한 방법",
      "기계학습 모델로 바꿔 본 결과 위험도에 쓰지 않음",
    ]);
    expect(screen.getByText("시험용 한계 문장입니다.")).toBeInTheDocument();
    expect(screen.queryByText(/분석 정보를 받으면/)).not.toBeInTheDocument();
  });

  it("넣지 못한 자료의 이름을 조사와 함께 잇고 까닭은 자료 품질 화면으로 잇는다", () => {
    ready();
    renderPanel();
    openAll();

    const missing = item("한계점", "넣지 못한 자료");
    expect(missing).toHaveTextContent("지질, 토양은 자료가 없어 넣지 못했습니다. 값을 지어내지 않고 비워 두었습니다.");
    expect(within(missing).getByRole("link", { name: "넣지 못한 까닭 보기" })).toHaveAttribute("href", "/quality/");
  });

  it("넣지 못한 자료가 없으면 그 항목을 두지 않는다", () => {
    ready(makeMeta({ missing_inputs: [] }));
    renderPanel();

    expect(itemHeadings("한계점")).not.toContain("넣지 못한 자료");
  });

  it("'지도 정보'는 배경지도, 표고와 경사, 분석 결과와 참고 자료 차례이고 분석 값을 적는다", () => {
    const meta = makeMeta({
      sources: [
        { dataset_id: "khs_designated_boundary", title: "시험 지정구역 자료", attribution: [], retrieved_at: "2026-12-20T07:00:00Z" },
        { dataset_id: "osm_gyeongju", title: "시험 경계·하천 자료", attribution: [], retrieved_at: null },
      ],
    });
    ready(meta);
    renderPanel();

    expect(itemHeadings("지도 정보")).toEqual(["배경지도", "표고와 경사", "분석 결과와 참고 자료"]);
    expect(item("지도 정보", "표고와 경사")).toHaveTextContent(
      "표고와 경사는 Copernicus DEM GLO-30(약 30m)으로 계산했습니다. 나무와 건물의 높이가 들어 있어 실제 땅보다 높게 나오는 곳이 있습니다. 등고선으로 그리지는 않으며, 격자를 누르면 그 자리의 값을 봅니다.",
    );
    const facts = item("지도 정보", "분석 결과와 참고 자료");
    const rows = within(facts)
      .getAllByText(/./, { selector: "dt" })
      .map((dt) => [dt.textContent, dt.nextElementSibling?.textContent]);
    expect(rows).toEqual([
      ["위험도·신뢰도·불확실성", "100m 격자로 계산한 값, 계산한 날 2026. 12. 20., 분석 ID R1-0000000000"],
      ["지정·보호구역", "시험 지정구역 자료, 수집 2026. 12. 20."],
      ["하천·경계", "시험 경계·하천 자료, 수집 기록 없음"],
    ]);
  });

  it("참고 자료의 출처가 분석 정보에 없으면 그 줄을 뺀다", () => {
    ready();
    renderPanel();

    const terms = within(item("지도 정보", "분석 결과와 참고 자료"))
      .getAllByText(/./, { selector: "dt" })
      .map((dt) => dt.textContent);
    expect(terms).toEqual(["위험도·신뢰도·불확실성"]);
  });

  it("'자료 출처'는 분석에 쓴 자료와 배경지도이고, 출처 표기를 원문 그대로 보인다", () => {
    const meta = makeMeta({
      sources: [
        { dataset_id: "a", title: "표고", attribution: ["© 첫 줄\n둘째 줄", "셋째 줄"], retrieved_at: "2026-12-20T07:00:00Z" },
        { dataset_id: "b", title: "경계", attribution: [], retrieved_at: null },
      ],
    });
    ready(meta);
    renderPanel();
    openAll();

    expect(itemHeadings("자료 출처")).toEqual(["분석에 쓴 자료", "배경지도"]);
    const list = screen.getByRole("list", { name: "분석에 쓴 자료" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0]!).getByText("© 첫 줄 둘째 줄", { exact: false }).textContent).toBe("© 첫 줄\n둘째 줄");
    expect(items[0]).toHaveTextContent("셋째 줄");
    expect(items[0]).toHaveTextContent("수집 2026. 12. 20.");
    expect(items[1]).toHaveTextContent("표기할 출처 문구가 없습니다.");
    expect(items[1]).toHaveTextContent("수집 기록 없음");
  });

  it("검증 방법과 결과를 범위와 함께 보인다", () => {
    ready();
    renderPanel();
    openAll();

    const table = screen.getByRole("table", { name: /숨긴 유산이 들어온 비율/ });
    const top = within(table).getByRole("rowheader", { name: "5%" }).closest("tr") as HTMLElement;
    expect(top).toHaveTextContent("30.0%");
    expect(top).toHaveTextContent("20.0–40.0%");
    expect(screen.getByRole("table", { name: /알려진 유산이 가까이 없을 때/ })).toBeInTheDocument();
    expect(screen.getByText("시험용 해석 문장입니다.")).toBeInTheDocument();
  });

  it("검증을 하지 않은 분석이면 그렇다고 적는다", () => {
    ready(makeMeta({ validation: null, model_comparison: null }));
    renderPanel();
    openAll();

    expect(screen.getByRole("heading", { level: 4, name: "얼마나 맞는지 확인한 방법" })).toBeInTheDocument();
    expect(screen.getByText("이 분석은 검증을 하지 않고 만들었습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("검증 결과 바로 아래에 모델 비교 묶음이 접힌 채로 있다", async () => {
    ready();
    renderPanel();
    openAll();

    const headings = itemHeadings("한계점");
    const validation = headings.indexOf("얼마나 맞는지 확인한 방법");
    expect(validation).toBeGreaterThanOrEqual(0);
    expect(headings[validation + 1]).toMatch(/^기계학습 모델로 바꿔 본 결과/);
    const comparison = screen.getByRole("button", { name: /기계학습 모델로 바꿔 본 결과/ });
    expect(comparison).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("table", { name: "상위 15% 면적에 들어온 유산의 비율" })).not.toBeInTheDocument();

    await userEvent.click(comparison);

    expect(screen.getByRole("table", { name: "상위 15% 면적에 들어온 유산의 비율" })).toBeInTheDocument();
  });

  it("모델 비교가 없는 분석이면 묶음을 그리지 않는다", () => {
    ready(makeMeta({ model_comparison: null }));
    renderPanel();

    expect(screen.getByRole("heading", { level: 4, name: "얼마나 맞는지 확인한 방법", hidden: true })).toBeInTheDocument();
    expect(screen.queryByText(/기계학습 모델로/)).not.toBeInTheDocument();
  });

  it("모든 것을 편 패널의 제목 단계가 건너뛰지 않는다", async () => {
    ready();
    historyReady();
    serve({ graph: "available", addresses: withAddresses() });
    const user = userEvent.setup();
    renderPanel();
    openAll();
    await screen.findByRole("table", { name: /자리를 찾은 근거/ });
    await user.click(screen.getByRole("button", { name: /기계학습 모델로 바꿔 본 결과/ }));

    const levels = within(panel()).getAllByRole("heading").map((node) => Number(node.tagName.slice(1)));
    expect(levels[0]).toBe(2);
    expect(Math.max(...levels)).toBe(5);
    levels.reduce((previous, level) => {
      expect(level).toBeLessThanOrEqual(previous + 1);
      return level;
    });
  });
});

describe("과거 지도의 설명", () => {
  it("과거 지도가 없으면 '한계점', '지도 정보', '자료 출처'에서 뺀다", () => {
    ready();
    renderPanel();

    expect(itemHeadings("한계점")).not.toContain("과거 지도");
    expect(itemHeadings("지도 정보")).not.toContain("과거 지도(옛 지형도)");
    expect(itemHeadings("자료 출처")).not.toContain("겹쳐 보는 자료");
  });

  it("'한계점'에 지금 지도와의 위치 차이를 적는다", () => {
    ready();
    historyReady();
    renderPanel();

    expect(itemHeadings("한계점").at(-1)).toBe("과거 지도");
    expect(item("한계점", "과거 지도")).toHaveTextContent("지금 지도와 보통 45m, 최대 1.2km 어긋납니다.");
  });

  it("과거 지도의 이름 바로 아래에 성격을 설명하는 세 단락을 둔다", () => {
    const map = makeHistoryMap();
    historyReady(map);
    renderPanel();
    openAll();

    const title = within(item("지도 정보", "과거 지도(옛 지형도)")).getByText(map.title);
    const about = [1, 2, 3].reduce<Element[]>((found) => [...found, (found.at(-1) ?? title).nextElementSibling!], []);
    expect(about.map((node) => node.textContent)).toEqual([
      "과거의 지형과 공간 환경을 참고하고 비교하기 위한 역사 자료입니다. 네 도엽의 여백에는 모두 저작권 소유자가 조선총독부, 인쇄·발행자가 육지측량부로 적혀 있습니다.",
      "이 지도를 보여 주는 것은 식민지 통치 기관이나 그 정책을 지지한다는 뜻이 아닙니다.",
      "화면에 겹쳐 보고 연구에 참고하는 자료입니다. 지금의 공식 측량 자료를 대신하지 않으며, 유적이 있다고 확정하는 근거로 쓰지 않습니다.",
    ]);
  });

  it.each([
    ["ko", "1900년 측도, 1903년 수정, 1940. 12. 28. 발행"],
    ["en", "surveyed 1900, revised 1903, published 1940-12-28"],
  ] as const)("아는 도엽은 발행일을 더해 적고(%s), 모르는 도엽은 지금처럼 적는다", (language, expected) => {
    setLanguage(language);
    const map = makeHistoryMap();
    const [known, unknown] = map.sheets;
    historyReady({ ...map, sheets: [{ ...known!, id: "jx966fj0824" }, unknown!] });
    renderPanel();
    openAll();

    const sheets = [...document.getElementById("info-map-content")!.querySelectorAll("li")].map((li) => li.textContent);
    expect(sheets[0]).toContain(expected);
    expect(sheets[1]).not.toMatch(/발행|published/);
  });

  it("'지도 정보' 맨 앞에 이름, 도엽, 위치 차이, 주의할 점, 출처, 이용 조건, 받은 날을 응답 그대로 적는다", () => {
    const map = makeHistoryMap();
    historyReady(map);
    renderPanel();
    openAll();

    expect(itemHeadings("지도 정보")[0]).toBe("과거 지도(옛 지형도)");
    const info = item("지도 정보", "과거 지도(옛 지형도)");
    expect(within(info).getByText(map.title)).toBeVisible();
    for (const note of map.notes) expect(within(info).getByText(note)).toBeVisible();
    expect(within(info).getByText("시험갑(試驗甲)").closest("li")).toHaveTextContent("1900년 측도, 1903년 수정");
    const link = within(info).getByRole("link", { name: "시험갑 원본 보기" });
    expect(link).toHaveAttribute("href", "https://purl.example.test/a");
    expect(link).toHaveAttribute("target", "_blank");
    expect(within(info).getByRole("link", { name: "시험을 원본 보기" })).toHaveAttribute("href", "https://purl.example.test/b");
    expect(info).toHaveTextContent("위치 차이는 보통 45m(최대 1.2km)이며, 분석한 땅의 55.5%를 덮습니다.");
    expect(within(info).getByText("시험 도서관 <원자료>")).toBeVisible();
    expect(within(info).getByText("시험용 이용 조건")).toBeVisible();
    expect(within(info).getByText(formatDate(map.retrieved_at))).toBeVisible();
  });

  it("'자료 출처'에 겹쳐 보는 자료의 출처와 이용 조건을 적는다", () => {
    ready();
    historyReady();
    renderPanel();

    const overlay = item("자료 출처", "겹쳐 보는 자료");
    expect(overlay).toHaveTextContent("과거 지도(옛 지형도)");
    expect(overlay).toHaveTextContent("시험 도서관 <원자료>");
    expect(overlay).toHaveTextContent("이용 조건: 시험용 이용 조건");
    expect(itemHeadings("자료 출처")).toEqual(["분석에 쓴 자료", "겹쳐 보는 자료", "배경지도"]);
  });
});

describe("주소 자료의 설명", () => {
  const calls = (fetchMock: ReturnType<typeof vi.fn>) =>
    fetchMock.mock.calls.filter(([url]) => String(url).includes(ADDRESSES)).length;

  it("'한계점'이나 '자료 출처'를 처음 펼 때 한 번만 요청한다", async () => {
    const fetchMock = serve({ addresses: withAddresses() });
    const user = userEvent.setup();
    renderPanel();
    await act(async () => undefined);
    expect(calls(fetchMock)).toBe(0);

    await user.click(toggle("유의사항"));
    await user.click(toggle("지도 정보"));
    expect(calls(fetchMock)).toBe(0);

    await user.click(toggle("자료 출처"));
    await screen.findByRole("heading", { level: 4, name: "주소 찾기에 쓴 자료" });
    expect(calls(fetchMock)).toBe(1);

    await user.click(toggle("자료 출처"));
    await user.click(toggle("한계점"));
    await user.click(toggle("자료 출처"));
    expect(calls(fetchMock)).toBe(1);
  });

  it("자료를 만들지 않았으면 두 항목을 두지 않는다", async () => {
    const fetchMock = serve();
    ready();
    renderPanel();
    openAll();
    await waitFor(() => expect(calls(fetchMock)).toBe(1));
    await act(async () => undefined);

    expect(itemHeadings("한계점")).not.toContain("주소로 찾은 자리");
    expect(itemHeadings("자료 출처")).not.toContain("주소 찾기에 쓴 자료");
  });

  it("주소 자료를 모르는 서버(404)도 두 항목을 두지 않는다", async () => {
    const fetchMock = stubFetch({ [ADDRESSES]: () => jsonResponse({ detail: "Not Found" }, { status: 404 }) });
    ready();
    renderPanel();
    openAll();
    await waitFor(() => expect(calls(fetchMock)).toBe(1));
    await act(async () => undefined);

    expect(itemHeadings("한계점")).not.toContain("주소로 찾은 자리");
    expect(screen.queryByText("주소 자료의 정보를 불러오지 못했습니다.")).not.toBeInTheDocument();
  });

  it("근거별 표는 수가 0인 줄을 빼고 주소 수와 비율을 적는다", async () => {
    serve({ addresses: withAddresses() });
    renderPanel();
    openAll();

    const table = await screen.findByRole("table", { name: "주소 1,000건의 자리를 찾은 근거" });
    const rows = within(table)
      .getAllByRole("row")
      .slice(1)
      .map((row) => Array.from(row.children, (cell) => cell.textContent));
    expect(rows).toEqual([
      ["건물 근처 100m", "140", "14.0%"],
      ["어림 150m", "300", "30.0%"],
      ["어림 300m", "250", "25.0%"],
      ["어림 500m", "110", "11.0%"],
      ["범위만 앎", "200", "20.0%"],
    ]);
  });

  it("공식 파일을 쓴 자료면 건물 출입구 줄이 있다", async () => {
    const places = makeAddressSummary().places.map((place) =>
      place.source === "official" ? { ...place, count: 900, percent: 90 } : place,
    );
    serve({ addresses: withAddresses(makeAddressSummary({ places })) });
    renderPanel();
    openAll();

    const table = await screen.findByRole("table", { name: "주소 1,000건의 자리를 찾은 근거" });
    expect(within(table).getByRole("rowheader", { name: "건물 출입구" }).closest("tr")).toHaveTextContent("90090.0%");
  });

  it("시험 결과는 거리마다 두 시험을 나란히 두고, 30보다 적은 수는 판단하기 어렵다고 적는다", async () => {
    serve({ addresses: withAddresses() });
    renderPanel();
    openAll();

    const table = await screen.findByRole("table", { name: "거리마다 확인한 시험 결과" });
    expect(within(table).getAllByRole("columnheader").map((node) => node.textContent)).toEqual([
      "거리",
      "숨기고 다시 찾은 시험에서 그 안에 든 비율",
      "OpenStreetMap 번지와 견준 결과",
    ]);
    const rows = within(table)
      .getAllByRole("row")
      .slice(1)
      .map((row) => Array.from(row.children, (cell) => cell.textContent));
    expect(rows).toEqual([
      ["100m", "–값 없음", "60곳 가운데 54곳"],
      ["150m", "97.0%", "51곳 가운데 47곳"],
      ["300m", "96.0%", "15곳 가운데 12곳수가 적어 판단하기 어려움"],
      ["500m", "95.0%수가 적어 판단하기 어려움", "4곳 가운데 3곳수가 적어 판단하기 어려움"],
    ]);
  });

  it("시험에 든 수가 0인 줄은 0%라고 하지 않고 값 없음으로 둔다", async () => {
    const checks: AddressSummary["checks"] = {
      hidden: { trials: 500, bands: [{ within_m: 150, count: 0, inside_percent: null }] },
      independent: {
        count: 0,
        groups: [{ source: "estimate", within_m: 150, count: 0, inside_count: 0, median_m: null }],
      },
    };
    serve({ addresses: withAddresses(makeAddressSummary({ checks })) });
    renderPanel();
    openAll();

    const table = await screen.findByRole("table", { name: "거리마다 확인한 시험 결과" });
    const rows = within(table)
      .getAllByRole("row")
      .slice(1)
      .map((row) => Array.from(row.children, (cell) => cell.textContent));
    expect(rows).toEqual([["150m", "–값 없음", "–값 없음"]]);
    expect(table).not.toHaveTextContent("수가 적어 판단하기 어려움");
  });

  it("서버가 적은 한계를 그대로 보이고, '자료 출처'에는 자료 이름, 기준일, 출처 표기를 적는다", async () => {
    serve({ addresses: withAddresses() });
    renderPanel();
    openAll();

    const limits = await screen.findByRole("heading", { level: 4, name: "주소로 찾은 자리" });
    for (const note of makeAddressSummary().notes) expect(within(limits.parentElement!).getByText(note)).toBeVisible();

    const list = within(item("자료 출처", "주소 찾기에 쓴 자료")).getByRole("list", { name: "주소 찾기에 쓴 자료" });
    const [first, second] = within(list).getAllByRole("listitem");
    expect(first).toHaveTextContent("시험용 주소 자료");
    expect(first).toHaveTextContent("시험용 주소 출처 표기");
    expect(first).toHaveTextContent("기준일 2026년 1월 자료");
    expect(second).toHaveTextContent("© 시험 첫 줄");
    expect(second).toHaveTextContent("시험 둘째 줄");
    expect(second).toHaveTextContent("기준일 알 수 없음");
  });

  it("일시로 적힌 기준일은 날짜로 적는다", async () => {
    const sources = makeAddressSummary().sources.map((source) => ({ ...source, valid_time: "2026-12-24T07:05:45Z" }));
    serve({ addresses: withAddresses(makeAddressSummary({ sources })) });
    renderPanel();
    openAll();

    const list = await screen.findByRole("list", { name: "주소 찾기에 쓴 자료" });
    expect(list).toHaveTextContent("기준일 2026. 12. 24.");
  });

  it("받지 못하면 두 곳에 알리고, 다시 시도해서 받는다", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    let broken = true;
    const fetchMock = serve({
      addresses: () =>
        broken
          ? jsonResponse({ error: { code: "data_not_ready", message: "주소 자료를 쓸 수 없습니다.", details: null } }, { status: 503 })
          : jsonResponse({ available: true, result: makeAddressSummary() }),
    });
    const user = userEvent.setup();
    ready();
    renderPanel();
    await user.click(toggle("한계점"));

    const failed = "주소 자료의 정보를 불러오지 못했습니다.";
    const limits = () => item("한계점", "주소로 찾은 자리");
    await waitFor(() => expect(screen.getAllByText(failed)).toHaveLength(2));
    expect(within(limits()).getByText(failed)).toBeVisible();
    await user.click(toggle("자료 출처"));
    expect(within(item("자료 출처", "주소 찾기에 쓴 자료")).getByText(failed)).toBeVisible();
    expect(calls(fetchMock)).toBe(1);

    broken = false;
    await user.click(within(limits()).getByRole("button", { name: "주소 자료 정보 다시 시도" }));

    expect(await within(limits()).findByRole("table", { name: /자리를 찾은 근거/ })).toBeVisible();
    expect(screen.queryByText("주소 자료의 정보를 불러오지 못했습니다.")).not.toBeInTheDocument();
    expect(calls(fetchMock)).toBe(2);
    // 서버가 오류로 답한 것은 형식 오류가 아니므로 콘솔에 남기지 않는다.
    expect(error).not.toHaveBeenCalled();
  });

  it("접었다 펴도 저절로 다시 요청하지 않는다", async () => {
    const fetchMock = serve({ addresses: () => jsonResponse({}, { status: 500 }) });
    const user = userEvent.setup();
    renderPanel();
    await user.click(toggle("한계점"));
    await waitFor(() => expect(screen.getAllByText("주소 자료의 정보를 불러오지 못했습니다.")).not.toHaveLength(0));

    await user.click(toggle("한계점"));
    await user.click(toggle("한계점"));

    expect(calls(fetchMock)).toBe(1);
  });
});

describe("정보 패널: 관계 화면으로 가는 링크", () => {
  const link = () => screen.queryByRole("link", { name: "유산의 관계 찾아보기" });

  it.each<FeatureStatus>(["available", "broken"])("관계 자료가 %s이면 '더 살펴보기' 맨 앞에 같은 창 링크를 둔다", async (status) => {
    serve({ graph: status });
    renderPanel();

    const found = await screen.findByRole("link", { name: "유산의 관계 찾아보기" });
    expect(found).toHaveAttribute("href", "/graph/");
    expect(found).not.toHaveAttribute("target");
    expect(within(item("안내", "더 살펴보기")).getAllByRole("link").map((node) => node.textContent)).toEqual([
      "개발 대안 비교",
      "유산의 관계 찾아보기",
      "자료 품질과 이용 조건",
    ]);
  });

  it("관계 자료가 없으면 링크를 두지 않는다", async () => {
    const fetchMock = serve({ graph: "missing" });
    renderPanel();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    await act(async () => undefined);
    expect(link()).not.toBeInTheDocument();
  });

  it("기능 상태를 받지 못하면 링크를 두지 않는다", async () => {
    const fetchMock = stubFetch({});
    renderPanel();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    await act(async () => undefined);
    expect(link()).not.toBeInTheDocument();
  });
});

describe("정보 패널: 더 살펴보기의 화면 목록", () => {
  it("옛 지도 위치 맞춤도 결과가 있으면 보이고, 메뉴와 같은 순서의 글머리표 목록이다", async () => {
    serve({ graph: "available", oldmap: "available", georef: "available" });
    renderPanel();

    await screen.findByRole("link", { name: "옛 지도 위치 맞춤 (시험판)" });
    const list = item("안내", "더 살펴보기").querySelector("ul")!;
    expect(list).toHaveClass("list-disc");
    expect(within(list).getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["개발 대안 비교", "/alternatives/"],
      ["유산의 관계 찾아보기", "/graph/"],
      ["옛 지도에서 읽은 땅 쓰임", "/oldmap/"],
      ["옛 지도 위치 맞춤 (시험판)", "/georef/"],
      ["자료 품질과 이용 조건", "/quality/"],
    ]);
    // 설명은 메뉴에만 있다.
    expect(list).not.toHaveTextContent("옛 지도를 맞추는 방법과 오차를 봅니다.");
  });

  it("영어 화면의 목록은 영어 이름이다", async () => {
    setLanguage("en");
    serve({ georef: "broken" });
    renderPanel();

    const link = await screen.findByRole("link", { name: "Align the old map (trial)" });
    const list = link.closest("ul")!;
    expect(within(list).getAllByRole("link").map((node) => node.textContent)).toEqual([
      "Compare alternatives",
      "Align the old map (trial)",
      "Data quality and terms of use",
    ]);
  });
});

describe("정보 패널: 옛 지도에서 읽은 땅 쓰임 화면으로 가는 링크", () => {
  const link = () => screen.queryByRole("link", { name: "옛 지도에서 읽은 땅 쓰임" });

  it.each<FeatureStatus>(["available", "broken"])("결과가 %s이면 '더 살펴보기'에 같은 창 링크를 둔다", async (status) => {
    serve({ graph: "available", oldmap: status });
    renderPanel();

    const found = await screen.findByRole("link", { name: "옛 지도에서 읽은 땅 쓰임" });
    expect(found).toHaveAttribute("href", "/oldmap/");
    expect(found).not.toHaveAttribute("target");
    expect(within(item("안내", "더 살펴보기")).getAllByRole("link").map((node) => node.textContent)).toEqual([
      "개발 대안 비교",
      "유산의 관계 찾아보기",
      "옛 지도에서 읽은 땅 쓰임",
      "자료 품질과 이용 조건",
    ]);
  });

  it("결과가 없으면 링크를 두지 않는다", async () => {
    const fetchMock = serve({ oldmap: "missing" });
    renderPanel();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    await act(async () => undefined);
    expect(link()).not.toBeInTheDocument();
  });
});

it("처음에는 묶음 다섯의 상태가 '안내'만 펴짐이다", () => {
  expect(INFO_GROUPS).toEqual(["guide", "cautions", "limits", "map", "sources"]);
  expect(initialInfoState.open).toEqual({ guide: true, cautions: false, limits: false, map: false, sources: false });
});
