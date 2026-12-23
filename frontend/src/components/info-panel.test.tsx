import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InfoPanel } from "@/components/info-panel";
import { DEFAULT_BASEMAP_STYLE_URL } from "@/lib/map/basemap-style";
import { messages } from "@/lib/messages.ko";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeMeta } from "@/test-utils/api-fixtures";

beforeEach(() => {
  useMapStore.setState(initialMapState);
});

function renderPanel(props: Partial<React.ComponentProps<typeof InfoPanel>> = {}) {
  const onClose = vi.fn();
  render(<InfoPanel open explicit={false} onClose={onClose} {...props} />);
  return { onClose };
}

describe("안내 패널", () => {
  it("제목이 '안내'인 보조 영역이고 네 구역이 순서대로 있다", () => {
    renderPanel();

    expect(screen.getByRole("complementary", { name: "안내" })).toHaveAttribute("id", "panel-info");
    const headings = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(headings).toEqual(["CHIGIS가 하는 일", "하지 않는 일", "세 가지 지표", "사용 데이터와 출처"]);
  });

  it("하지 않는 일을 모두 적는다", () => {
    renderPanel();

    for (const item of messages.info.limits.items) {
      expect(screen.getByText(item)).toBeInTheDocument();
    }
    expect(screen.getByText(/유적이 있는 위치를 확정하지 않습니다/)).toBeInTheDocument();
    expect(screen.getByText(/인허가, 보존, 법적 판단을 하지 않습니다/)).toBeInTheDocument();
    expect(screen.getByText(/발견 확률이나 정확도가 아닙니다/)).toBeInTheDocument();
    expect(screen.getByText(/점수가 낮아도 유적이 없다는 뜻이 아닙니다/)).toBeInTheDocument();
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
      expect(screen.getByText(term, { selector: "dt" })).toBeInTheDocument();
    }
    expect(screen.getByText("화면 표시 EPSG:3857")).toBeInTheDocument();
    expect(screen.getByText(/실제 지도 데이터\(OpenStreetMap 기반\)입니다\. 가상 데이터가 아닙니다\./)).toBeInTheDocument();
  });

  it("기본 배경지도의 출처 표기를 링크로 보인다", () => {
    renderPanel();

    const credit = screen.getByText("출처 표기", { selector: "dt" }).nextElementSibling as HTMLElement;
    expect(credit).toHaveTextContent("OpenFreeMap © OpenMapTiles Data from OpenStreetMap");
    const links = within(credit).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual(["© OpenMapTiles", "OpenStreetMap"]);
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      "https://openmaptiles.org",
      "https://www.openstreetmap.org/copyright",
    ]);
    for (const link of screen.getAllByRole("link")) {
      expect(link).toHaveAttribute("target", "_blank");
      expect(link.getAttribute("rel")).toContain("noopener");
      expect(link.getAttribute("rel")).toContain("noreferrer");
    }
    expect(screen.getByRole("link", { name: "OpenFreeMap" })).toHaveAttribute(
      "href",
      "https://openfreemap.org",
    );
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
      "https://openfreemap.org",
      "https://openmaptiles.org",
      "https://www.openstreetmap.org/copyright",
      "/quality/",
    ]);
  });

  it.each([
    ["분석 정보를 받기 전", undefined],
    ["분석 정보를 받은 뒤", makeMeta()],
  ])("데이터와 출처 묶음 끝에 자료 품질 화면을 새 탭에서 여는 링크가 있다(%s)", (_, meta) => {
    if (meta) useMapStore.setState({ metaState: { status: "ready", meta } });
    renderPanel();

    const link = screen.getByRole("link", { name: "자료 품질과 이용 조건 자세히 보기" });
    expect(link).toHaveAttribute("href", "/quality/");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    const section = screen.getByRole("heading", { level: 3, name: "사용 데이터와 출처" }).closest("section") as HTMLElement;
    expect(section.lastElementChild).toContainElement(link);
  });

  it("배경지도 스타일 주소를 바꿔 쓰면 제공처를 단정하지 않는다", () => {
    renderPanel({ styleUrl: "https://styles.example.test/custom.json" });

    expect(screen.getByText("설정에서 지정한 배경지도 스타일")).toBeInTheDocument();
    expect(screen.getByText("지도 오른쪽 아래에 표시됩니다.")).toBeInTheDocument();
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(["/quality/"]);
    expect(screen.queryByText(/OpenFreeMap/)).not.toBeInTheDocument();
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

    const text = screen.getByRole("complementary", { name: "안내" }).textContent ?? "";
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

    expect(screen.queryByRole("complementary", { name: "안내" })).not.toBeInTheDocument();
  });
});

describe("분석 정보를 받은 안내", () => {
  const ready = () => useMapStore.setState({ metaState: { status: "ready", meta: makeMeta() } });

  it("데이터와 출처 앞에 분석 결과의 한계를 적는다", () => {
    ready();
    renderPanel();

    const headings = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(headings).toEqual([
      "CHIGIS가 하는 일",
      "하지 않는 일",
      "세 가지 지표",
      "분석 결과의 한계",
      "얼마나 맞는지 확인한 방법",
      "기계학습 모델로 바꿔 본 결과 위험도에 쓰지 않음",
      "사용 데이터와 출처",
    ]);
    expect(screen.getByText("시험용 한계 문장입니다.")).toBeInTheDocument();
    expect(screen.getByText("지금 화면에서는 배경지도와 분석 자료를 씁니다.")).toBeInTheDocument();
  });

  it("분석에 쓴 자료의 출처 표기를 원문 그대로 보인다", () => {
    const meta = makeMeta();
    useMapStore.setState({
      metaState: {
        status: "ready",
        meta: {
          ...meta,
          sources: [
            { dataset_id: "a", title: "표고", attribution: ["© 첫 줄\n둘째 줄", "셋째 줄"], retrieved_at: "2026-12-20T07:00:00Z" },
            { dataset_id: "b", title: "경계", attribution: [], retrieved_at: null },
          ],
        },
      },
    });
    renderPanel();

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

    const table = screen.getByRole("table", { name: /숨긴 유산이 들어온 비율/ });
    const top = within(table).getByRole("rowheader", { name: "5%" }).closest("tr") as HTMLElement;
    expect(top).toHaveTextContent("30.0%");
    expect(top).toHaveTextContent("20.0–40.0%");
    expect(screen.getByRole("table", { name: /알려진 유산이 가까이 없을 때/ })).toBeInTheDocument();
    expect(screen.getByText("시험용 해석 문장입니다.")).toBeInTheDocument();
  });

  it("검증을 하지 않은 분석이면 그렇다고 적는다", () => {
    useMapStore.setState({ metaState: { status: "ready", meta: makeMeta({ validation: null }) } });
    renderPanel();

    expect(screen.getByRole("heading", { level: 3, name: "얼마나 맞는지 확인한 방법" })).toBeInTheDocument();
    expect(screen.getByText("이 분석은 검증을 하지 않고 만들었습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("검증 결과 바로 아래에 모델 비교 묶음이 접힌 채로 있다", async () => {
    ready();
    renderPanel();

    const headings = screen.getAllByRole("heading", { level: 3 }).map((node) => node.textContent);
    const validation = headings.indexOf("얼마나 맞는지 확인한 방법");
    expect(validation).toBeGreaterThanOrEqual(0);
    expect(headings[validation + 1]).toMatch(/^기계학습 모델로 바꿔 본 결과/);
    const toggle = screen.getByRole("button", { name: /기계학습 모델로 바꿔 본 결과/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("table", { name: "상위 15% 면적에 들어온 유산의 비율" })).not.toBeInTheDocument();

    await userEvent.click(toggle);

    expect(screen.getByRole("table", { name: "상위 15% 면적에 들어온 유산의 비율" })).toBeInTheDocument();
    const levels = within(screen.getByRole("complementary", { name: "안내" }))
      .getAllByRole("heading")
      .map((node) => Number(node.tagName.slice(1)));
    levels.reduce((previous, level) => {
      expect(level).toBeLessThanOrEqual(previous + 1);
      return level;
    });
  });

  it("모델 비교가 없는 분석이면 묶음을 그리지 않는다", () => {
    useMapStore.setState({ metaState: { status: "ready", meta: makeMeta({ model_comparison: null }) } });
    renderPanel();

    expect(screen.getByRole("heading", { level: 3, name: "얼마나 맞는지 확인한 방법" })).toBeInTheDocument();
    expect(screen.queryByText(/기계학습 모델로/)).not.toBeInTheDocument();
  });

  it("패널의 제목 단계가 건너뛰지 않는다", () => {
    ready();
    renderPanel();

    const panel = screen.getByRole("complementary", { name: "안내" });
    const levels = within(panel).getAllByRole("heading").map((node) => Number(node.tagName.slice(1)));
    levels.reduce((previous, level) => {
      expect(level).toBeLessThanOrEqual(previous + 1);
      return level;
    });
  });

  it("배경 없음이면 분석 자료만 쓴다고 알린다", () => {
    ready();
    useMapStore.setState({ basemap: "none" });
    renderPanel();
    expect(screen.getByText(/분석 자료만 씁니다/)).toBeInTheDocument();
  });
});
