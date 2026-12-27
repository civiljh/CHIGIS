import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GraphScreen } from "@/components/graph/graph-screen";
import type { GraphResult } from "@/lib/api/graph";
import { LONG_NAME, NAME, SITE, code, makeGraphResult, makeHeritage } from "@/lib/graph/testing";
import { writeAddress } from "@/lib/graph/address";
import { graphMessages } from "@/lib/graph/messages";
import { setLanguage } from "@/lib/i18n/language";
import { makeMeta } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { installMatchMedia } from "@/test-utils/match-media";

/** 시험용 유산의 좌표를 모두 담는 상자(실제 경계가 아니다) */
const BOUNDARY = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: [
          [129.04, 35.72],
          [129.44, 35.72],
          [129.44, 35.96],
          [129.04, 35.96],
          [129.04, 35.72],
        ],
      },
    },
  ],
};

function serve(options: { result?: GraphResult | null; meta?: () => Response; boundary?: () => Response } = {}) {
  const result = options.result === undefined ? makeGraphResult() : options.result;
  return stubFetch({
    "/api/v1/graph": () => jsonResponse({ available: result !== null, result }),
    "/api/v1/meta": options.meta ?? (() => jsonResponse(makeMeta())),
    "/tiles/boundary.geojson": options.boundary ?? (() => jsonResponse(BOUNDARY)),
  });
}

/** 주소의 해시를 정하고 화면을 연 뒤 자료가 들어올 때까지 기다린다. */
async function open(hash = "") {
  window.location.hash = hash;
  render(<GraphScreen />);
  await screen.findByRole("heading", { name: "찾기" });
  return userEvent.setup();
}

const region = (name: string) => screen.getByRole("region", { name });
const title = () => screen.getByRole("heading", { level: 2, name: /^(유산|인물|절|문헌) / });
const side = (name: RegExp) => screen.getByRole("list", { name });
const rowNames = (name: RegExp) =>
  within(side(name))
    .getAllByRole("link")
    .map((link) => link.getAttribute("title"));
const dots = (kind: string) => document.querySelectorAll(`[data-dot="${kind}"]`).length;
const diagramPaths = () => [...document.querySelectorAll('svg[preserveAspectRatio="none"] path')];

beforeEach(() => {
  window.location.hash = "";
});

describe("열 때", () => {
  it("제목, 안내 두 문장, 지도로 돌아가는 링크를 두고 받는 동안을 알린다", async () => {
    serve();
    render(<GraphScreen />);

    expect(screen.getByRole("heading", { level: 1, name: "유산의 관계 찾아보기" })).toBeInTheDocument();
    expect(
      screen.getByText("국가유산청 설명문에 나오는 인물·절·문헌과 지정·보호구역의 거리로 유산을 잇습니다."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("선은 이름이 나오거나 가깝다는 뜻입니다. 역사적 관계나 같은 시기를 증명하지 않습니다."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "지도로 돌아가기" })).toHaveAttribute("href", "/");
    expect(screen.getByText("불러오는 중입니다.")).toHaveAttribute("role", "status");
    await screen.findByRole("heading", { name: "찾기" });
  });

  it("아직 만들지 않았으면 만드는 방법을 알린다", async () => {
    serve({ result: null });
    render(<GraphScreen />);

    const note = await screen.findByRole("note");
    expect(note).toHaveTextContent(
      "관계 자료를 아직 만들지 않았습니다. 서버에서 python -m chigis.graph를 실행하면 볼 수 있습니다.",
    );
    expect(screen.queryByRole("heading", { name: "찾기" })).not.toBeInTheDocument();
  });

  it("결과를 쓸 수 없으면 서버의 문장을 보이고 다시 시도하면 보인다", async () => {
    const message = "시험용 안내: 명령을 다시 실행하세요.";
    stubFetch({
      "/api/v1/graph": () => jsonResponse({ error: { code: "data_not_ready", message, details: null } }, { status: 503 }),
      "/api/v1/meta": () => jsonResponse(makeMeta()),
    });
    render(<GraphScreen />);
    expect(await screen.findByText(message)).toBeInTheDocument();

    serve();
    await userEvent.setup().click(screen.getByRole("button", { name: "관계 자료 다시 시도" }));
    expect(await screen.findByRole("heading", { name: "찾기" })).toBeInTheDocument();
  });

  it("연결하지 못하면 실패를 알리고 다시 시도 단추를 둔다", async () => {
    stubFetch({});
    render(<GraphScreen />);

    const note = await screen.findByRole("note");
    expect(note).toHaveTextContent("관계 자료를 불러오지 못했습니다.");
    expect(note).toHaveTextContent("서버에 연결하지 못했습니다.");
    expect(screen.getByRole("button", { name: "관계 자료 다시 시도" })).toBeInTheDocument();
  });

  it("가리키는 것이 어긋난 자료는 형식 오류로 알린다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    serve({ result: makeGraphResult({ relations: [{ a: code(1), b: code(99), kind: "near", value: 1 }] }) });
    render(<GraphScreen />);

    expect(await screen.findByRole("note")).toHaveTextContent("서버가 보낸 결과의 형식이 달라 표시하지 못했습니다.");
  });
});

describe("고르지 않았을 때", () => {
  it("규모, 여러 유산에 나오는 이름, 관계가 없는 유산, 잇지 않은 이름을 보인다", async () => {
    serve();
    await open();

    const size = region("자료의 규모");
    expect(size).toHaveTextContent("유산22건");
    expect(size).toHaveTextContent("이름5개인물 2 · 절 2 · 문헌 1");
    expect(size).toHaveTextContent("글의 관계20건");
    expect(size).toHaveTextContent("공간 관계22건");
    const names = within(region("여러 유산에 나오는 이름")).getAllByRole("listitem");
    expect(names.map((item) => item.textContent)).toEqual([
      "인물 가온왕유산 10곳",
      "인물 나래대사유산 3곳",
      "절 시험용 가온사유산 3곳",
      "절 먼마을사유산 2곳",
      "문헌 시험용 기록유산 2곳",
    ]);
    expect(region("관계가 없는 유산")).toHaveTextContent("이름이 하나도 없는 유산7곳");
    expect(region("관계가 없는 유산")).toHaveTextContent("아무 관계도 없는 유산1곳");
    expect(region("가를 수 없어 잇지 않은 이름")).toHaveTextContent("가온 2번, 나래 1번");
  });

  it("아래에 서버의 주의 문장, 만든 날짜, 계산 방법, 분석 ID를 보인다", async () => {
    serve();
    await open();

    const footer = region("읽는 법과 한계");
    expect(within(footer).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "시험용 읽는 법 문장입니다.",
      "시험용 한계 문장입니다.",
    ]);
    expect(footer).toHaveTextContent("만든 날짜2026. 1. 2.");
    expect(footer).toHaveTextContent("계산 방법PostGIS와 Shapely로 함께 확인함");
    expect(footer).toHaveTextContent("분석 IDR1-0000000000");
    expect(footer).not.toHaveTextContent("지금 분석과 다른 분석");
  });

  it("분석 정보의 ID와 다르면 경고하고, 데이터베이스 없이 만들었으면 그렇게 적는다", async () => {
    serve({
      result: makeGraphResult({
        analysis_id: "R1-aaaaaaaaaa",
        spatial: { near_distance_m: 500, method: "shapely", postgis_version: null, verified: false },
      }),
    });
    await open();

    const footer = region("읽는 법과 한계");
    await within(footer).findByText("지금 분석과 다른 분석의 도형으로 만든 관계입니다.");
    expect(footer).toHaveTextContent("계산 방법Shapely로 계산함");
  });

  it("모르는 항목의 주소면 알리고 고르지 않은 화면을 보인다", async () => {
    serve();
    await open(writeAddress("person:모르는이"));

    expect(screen.getByText("이 자료에 없는 항목입니다.")).toBeInTheDocument();
    expect(region("자료의 규모")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "관계 그림" })).not.toBeInTheDocument();
  });
});

describe("유산을 골랐을 때", () => {
  it("이름과 사실, 관계 그림을 보이고 처음 열 때는 초점을 옮기지 않는다", async () => {
    serve();
    await open(writeAddress(SITE.pagoda));

    expect(title()).toHaveTextContent("시험용 가온사 삼층석탑");
    expect(screen.getByText("유산 · 보물 · 불교유산 · 시험 시대 8세기")).toBeInTheDocument();
    expect(screen.queryByText("지금 자리는 옮긴 뒤의 자리입니다.")).not.toBeInTheDocument();
    expect(rowNames(/^설명문·이름에 나오는 이름 5개$/)).toEqual([
      "가온왕",
      "나래대사",
      "먼마을사",
      "시험용 가온사",
      "시험용 기록",
    ]);
    expect(rowNames(/^겹치거나 500m 안의 유산 18곳$/)).toEqual([
      "시험용 사랑 비석",
      "시험용 나래 고분",
      "시험용 바다 절터",
      "시험용 라온 서원",
      "시험용 다온 산성",
      ...[9, 10, 11, 12, 13, 14, 15].map((n) => `시험용 자람 유산 ${n}`),
    ]);
    const neighbors = within(side(/^겹치거나 500m 안의 유산/));
    expect(neighbors.getByRole("link", { name: "유산 시험용 사랑 비석 같은 구역 · 겹침 500㎡" })).toBeInTheDocument();
    expect(neighbors.getByRole("link", { name: "유산 시험용 나래 고분 겹침 3,240㎡ · 안에 있음" })).toBeInTheDocument();
    expect(neighbors.getByRole("link", { name: "유산 시험용 바다 절터 겹침 1㎡ 미만 · 품고 있음" })).toBeInTheDocument();
    expect(neighbors.getByRole("link", { name: "유산 시험용 라온 서원 맞닿음" })).toBeInTheDocument();
    expect(neighbors.getByRole("link", { name: "유산 시험용 다온 산성 120m" })).toBeInTheDocument();
    expect(document.activeElement).toBe(document.body);
  });

  it("12줄까지 보이고 더 보기로 모두 펴며 선도 함께 늘어난다", async () => {
    serve();
    const user = await open(writeAddress(SITE.pagoda));

    const list = () => within(side(/^겹치거나 500m 안의 유산/)).getAllByRole("link");
    expect(list()).toHaveLength(12);
    // 옅은 선 10(왼쪽 이름이 오른쪽 12줄에도 나옴) + 가운데 선 5 + 12
    expect(diagramPaths()).toHaveLength(27);

    const more = screen.getByRole("button", { name: "나머지 6개 더 보기" });
    expect(more).toHaveAttribute("aria-expanded", "false");
    await user.click(more);
    expect(list()).toHaveLength(18);
    expect(list().at(-1)).toHaveAttribute("title", LONG_NAME);
    expect(diagramPaths()).toHaveLength(36);
    expect(screen.queryByRole("button", { name: "나머지 6개 더 보기" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "처음 12개만 보기" }));
    expect(list()).toHaveLength(12);
  });

  it("선의 모양이 관계를 가르고 범례가 뜻을 적는다", async () => {
    serve();
    await open(writeAddress(SITE.pagoda));

    // 오른쪽 12줄의 선은 목록의 순서와 같다.
    const main = diagramPaths().slice(-12);
    expect(main.map((path) => path.getAttribute("stroke-width"))).toEqual([
      "3.5",
      "3.5",
      "3.5",
      ...Array.from({ length: 9 }, () => "1.5"),
    ]);
    expect(main.map((path) => path.getAttribute("stroke-dasharray"))).toEqual([
      null,
      null,
      null,
      ...Array.from({ length: 9 }, () => "5 4"),
    ]);
    const legend = within(region("관계 그림")).getByRole("list", { name: "그림 읽는 법" });
    expect(within(legend).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "실선: 설명문이나 유산 이름에 나옴",
      "굵은 실선: 구역이 겹치거나 한쪽 안에 있음",
      "점선: 500m 안",
      "옅은 선: 왼쪽 이름이 오른쪽 유산에도 나옴",
    ]);
    expect(region("관계 그림")).toHaveTextContent("‘품고 있음’은 그 줄의 유산 지정구역 안에 고른 유산이 있다는 뜻입니다.");
  });

  it("줄에 올리거나 초점이 가면 이어진 줄만 또렷하게 한다", async () => {
    serve();
    const user = await open(writeAddress(SITE.pagoda));
    const row = (list: RegExp, name: string) => within(side(list)).getByTitle(name).closest("li")!;
    const faded = (element: HTMLElement) => element.classList.contains("opacity-40");
    const names = /^설명문·이름에 나오는 이름/;
    const sites = /^겹치거나 500m 안의 유산/;

    await user.hover(row(names, "나래대사"));
    expect(faded(row(names, "나래대사"))).toBe(false);
    expect(faded(row(names, "가온왕"))).toBe(true);
    expect(faded(row(sites, "시험용 다온 산성"))).toBe(false);
    expect(faded(row(sites, "시험용 나래 고분"))).toBe(true);
    await user.unhover(row(names, "나래대사"));
    expect(faded(row(names, "가온왕"))).toBe(false);

    // 자판의 초점도 같다. 고분은 왼쪽의 가온왕과 이어진다.
    within(side(sites)).getByTitle("시험용 나래 고분").focus();
    await waitFor(() => expect(faded(row(names, "나래대사"))).toBe(true));
    expect(faded(row(names, "가온왕"))).toBe(false);
  });

  it("유산의 이름에만 나오는 이름은 그렇게 적고, 근거 문장이 없는 유산도 열린다", async () => {
    serve();
    await open(writeAddress(SITE.relic));

    const evidence = region("근거 문장");
    expect(evidence).toHaveTextContent("인물 나래대사유산 이름에 들어 있음");
    expect(evidence).not.toHaveTextContent("설명문: 국가유산청");
    expect(side(/^설명문·이름에 나오는 이름 1개$/)).toBeInTheDocument();
    expect(screen.getByText("500m 안에 다른 지정·보호구역이 없습니다.")).toBeInTheDocument();
  });

  it("아무 관계도 없으면 두 쪽에 이유를 적는다", async () => {
    serve();
    await open(writeAddress(SITE.rock));

    // 이어진 유산이 없으면 그 점의 설명도 없다.
    expect(await screen.findByRole("img", { name: "이어진 유산 0곳의 위치" })).toBeInTheDocument();
    expect(region("위치")).not.toHaveTextContent("진한 점: 이어진 유산");

    expect(screen.getByText("설명문에서 찾은 이름이 없습니다.")).toBeInTheDocument();
    expect(screen.getByText("500m 안에 다른 지정·보호구역이 없습니다.")).toBeInTheDocument();
    expect(screen.getByText("이 유산의 설명문과 이름에서 찾은 이름이 없습니다.")).toBeInTheDocument();
    // 유형이 없는 자연유산은 유형을 적지 않고 시대가 없으면 그렇다고 적는다.
    expect(screen.getByText("유산 · 천연 시험 · 시대 정보 없음")).toBeInTheDocument();
  });

  it("옮겨진 유산은 지금 자리가 옮긴 뒤의 자리라고 적는다", async () => {
    serve();
    await open(writeAddress(SITE.academy));
    expect(screen.getByText("지금 자리는 옮긴 뒤의 자리입니다.")).toBeInTheDocument();
  });

  it("근거 문장을 순서대로 보이고 이름을 표시해 링크로 둔다", async () => {
    serve();
    await open(writeAddress(SITE.pagoda));

    const evidence = region("근거 문장");
    const sentences = within(evidence).getAllByRole("listitem");
    expect(sentences).toHaveLength(3);
    expect(sentences[0]).toHaveTextContent("가온왕 3년(102)에 나래대사가 시험용 가온사를 지었다는 시험 문장입니다.");
    expect(sentences[1]).toHaveTextContent("시험용 기록에는 가온왕이 탑을 보았다고 적은 시험 문장입니다.");
    const link = within(sentences[0]!).getByRole("link", { name: "나래대사" });
    expect(link).toHaveAttribute("href", writeAddress(NAME.monk));
    expect(link.closest("mark")).not.toBeNull();
    expect(evidence).toHaveTextContent("설명문: 국가유산청");
    expect(evidence).not.toHaveTextContent("연표와 맞지 않음");
  });

  it("연표와 맞지 않는 곳을 글로 알리고 판단하지 않았다고 적는다", async () => {
    serve();
    await open(writeAddress(SITE.tomb));

    const evidence = region("근거 문장");
    expect(evidence).toHaveTextContent("가온왕연표와 맞지 않음 1년(999)에 쌓았다고 전하는 시험 문장입니다.");
    expect(evidence).toHaveTextContent("글과 연표 가운데 어느 쪽이 맞는지는 판단하지 않았습니다.");
  });

  it("위치 그림에 모든 유산, 이어진 유산, 고른 유산을 그린다", async () => {
    serve();
    await open(writeAddress(SITE.pagoda));

    expect(await screen.findByRole("img", { name: "이어진 유산 18곳의 위치" })).toBeInTheDocument();
    expect([dots("all"), dots("connected"), dots("selected")]).toEqual([22, 18, 1]);
    expect(region("위치")).toHaveTextContent("테두리 점: 고른 유산");
  });

  it("분석 정보를 받지 못하면 위치 그림만 뺀다", async () => {
    serve({
      meta: () => jsonResponse({ error: { code: "data_not_ready", message: "없음", details: null } }, { status: 503 }),
    });
    await open(writeAddress(SITE.pagoda));

    expect(await within(region("위치")).findByText("경계를 받지 못해 위치 그림을 보이지 않습니다.")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(rowNames(/^설명문·이름에 나오는 이름/)).toHaveLength(5);
  });

  it("경계만 받지 못해도 위치 그림만 빠지고 분석 ID 경고는 남는다", async () => {
    serve({
      result: makeGraphResult({ analysis_id: "R1-aaaaaaaaaa" }),
      boundary: () => jsonResponse({}, { status: 500 }),
    });
    await open(writeAddress(SITE.pagoda));

    expect(await within(region("위치")).findByText("경계를 받지 못해 위치 그림을 보이지 않습니다.")).toBeInTheDocument();
    expect(screen.getByText("지금 분석과 다른 분석의 도형으로 만든 관계입니다.")).toBeInTheDocument();
  });
});

describe("이름을 골랐을 때", () => {
  it("사실과 함께 나온 이름, 나오는 유산을 보인다", async () => {
    serve();
    await open(writeAddress(NAME.king));

    expect(title()).toHaveTextContent("가온왕");
    expect(screen.getByText("인물 · 시험나라 · 왕 · 100년 즉위")).toBeInTheDocument();
    expect(rowNames(/^같은 문장에 함께 나온 이름 3개$/)).toEqual(["나래대사", "시험용 가온사", "시험용 기록"]);
    const sites = within(side(/^이 이름이 나오는 유산 10곳$/));
    expect(sites.getByRole("link", { name: "유산 시험용 가온사 삼층석탑 2번 나옴" })).toBeInTheDocument();
    expect(sites.getByRole("link", { name: "유산 시험용 나래 고분 1번 나옴" })).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "이어진 유산 10곳의 위치" })).toBeInTheDocument();
    expect(dots("selected")).toBe(0);
  });

  it("근거를 유산마다 묶어 처음 6곳만 펴 두고 고른 이름은 진하게 표시한다", async () => {
    serve();
    const user = await open(writeAddress(NAME.king));

    const groups = within(region("근거 문장")).getAllByRole("button");
    expect(groups.map((button) => button.getAttribute("aria-expanded"))).toEqual([
      "true",
      "true",
      "true",
      "true",
      "true",
      "true",
      "false",
      "false",
      "false",
      "false",
    ]);
    expect(groups[0]).toHaveTextContent("시험용 가온사 삼층석탑 2문장");
    const first = within(document.getElementById(`evidence-${SITE.pagoda}-content`)!);
    const mark = first.getAllByText("가온왕", { selector: "mark" })[0]!;
    expect(mark).toHaveClass("font-semibold");
    expect(within(mark).queryByRole("link")).not.toBeInTheDocument();
    expect(first.getByRole("link", { name: "나래대사" })).toHaveAttribute("href", writeAddress(NAME.monk));
    expect(first.getByRole("link", { name: "시험용 가온사 삼층석탑 이 유산 보기" })).toHaveAttribute(
      "href",
      writeAddress(SITE.pagoda),
    );
    expect(first.getByText("설명문: 국가유산청")).toBeInTheDocument();

    await user.click(groups[6]!);
    expect(groups[6]).toHaveAttribute("aria-expanded", "true");
  });

  it("유산 이름에만 나온 곳은 횟수 대신 그렇게 적는다", async () => {
    serve();
    await open(writeAddress(NAME.monk));

    const sites = within(side(/^이 이름이 나오는 유산 3곳$/));
    expect(sites.getByRole("link", { name: "유산 시험용 나래대사 부도 유산 이름에 들어 있음" })).toBeInTheDocument();
    expect(document.getElementById(`evidence-${SITE.relic}-content`)).toHaveTextContent("유산 이름에 들어 있음");
    expect(screen.queryByText(/0번 나옴/)).not.toBeInTheDocument();
  });
});

describe("옮겨 가기", () => {
  it("그림의 줄을 누르면 그 항목으로 가고 초점이 제목으로 가며 뒤로 갈 수 있다", async () => {
    serve();
    const user = await open(writeAddress(SITE.pagoda));

    await user.click(within(side(/^겹치거나 500m 안의 유산/)).getByTitle("시험용 나래 고분"));
    await waitFor(() => expect(title()).toHaveTextContent("시험용 나래 고분"));
    expect(document.activeElement).toBe(title());
    expect(window.location.hash).toBe(writeAddress(SITE.tomb));
    expect(screen.getByText("유산 · 사적 · 고분·묘 · 시대 정보 없음")).toBeInTheDocument();

    window.history.back();
    await waitFor(() => expect(title()).toHaveTextContent("시험용 가온사 삼층석탑"));
    expect(document.activeElement).toBe(title());
  });

  it("문장 안의 이름을 누르면 그 이름으로 간다", async () => {
    serve();
    const user = await open(writeAddress(SITE.tomb));

    await user.click(within(region("근거 문장")).getByRole("link", { name: "가온왕" }));
    await waitFor(() => expect(title()).toHaveTextContent("가온왕"));
    expect(document.activeElement).toBe(title());
  });
});

describe("찾기", () => {
  it("띄어쓰기를 무시하고 찾아 고르며 종류로 거른다", async () => {
    serve();
    const user = await open();
    const finder = region("찾기");
    const results = () =>
      within(within(finder).getByRole("list", { name: "찾은 항목" }))
        .queryAllByRole("link")
        .map((link) => link.textContent);

    await user.type(within(finder).getByRole("searchbox", { name: "이름" }), "  가 온왕 ");
    expect(results()).toEqual(["인물 가온왕"]);
    expect(within(finder).getByRole("status")).toHaveTextContent("1개");

    await user.clear(within(finder).getByRole("searchbox", { name: "이름" }));
    await user.selectOptions(within(finder).getByRole("combobox", { name: "종류" }), "절");
    expect(results()).toEqual(["절 먼마을사", "절 시험용 가온사"]);

    await user.click(within(finder).getByRole("link", { name: "절 먼마을사" }));
    await waitFor(() => expect(title()).toHaveTextContent("먼마을사"));
    expect(within(finder).getByRole("link", { name: "절 먼마을사" })).toHaveAttribute("aria-current", "true");
    expect(screen.getByText("절 · 경주 밖의 절 · 시험 고을")).toBeInTheDocument();
  });

  it("Enter로 첫 결과를 고르고, 맞는 것이 없으면 알린다", async () => {
    serve();
    const user = await open();
    const box = within(region("찾기")).getByRole("searchbox", { name: "이름" });

    await user.type(box, "없는이름");
    expect(within(region("찾기")).getByRole("status")).toHaveTextContent("맞는 항목이 없습니다.");
    await user.type(box, "{Enter}");
    expect(window.location.hash).toBe("");

    await user.clear(box);
    await user.type(box, "나래대사{Enter}");
    await waitFor(() => expect(title()).toHaveTextContent("나래대사"));
  });

  it("결과는 50개까지 보이고 전체 수를 적는다", async () => {
    const many = Array.from({ length: 70 }, (_, index) => makeHeritage(100 + index));
    serve({ result: makeGraphResult({ heritage: [...makeGraphResult().heritage, ...many] }) });
    await open();

    const finder = region("찾기");
    expect(within(finder).getAllByRole("link")).toHaveLength(50);
    expect(within(finder).getByRole("status")).toHaveTextContent("97개 가운데 50개를 보입니다.");
  });

  it("좁은 화면에서는 하나를 고르면 접고, 다시 펼 수 있다", async () => {
    installMatchMedia(360);
    serve();
    const user = await open(writeAddress(SITE.pagoda));

    const toggle = screen.getByRole("button", { name: "찾기 펼치기" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("searchbox", { name: "이름" })).not.toBeInTheDocument();

    await user.click(toggle);
    expect(screen.getByRole("searchbox", { name: "이름" })).toBeInTheDocument();
    await user.click(within(region("찾기")).getByRole("link", { name: "인물 가온왕" }));
    await waitFor(() => expect(title()).toHaveTextContent("가온왕"));
    expect(screen.getByRole("button", { name: "찾기 펼치기" })).toHaveAttribute("aria-expanded", "false");
  });

  it("좁은 화면에서도 고르지 않았으면 펴 둔다", async () => {
    installMatchMedia(360);
    serve();
    await open();

    expect(screen.getByRole("searchbox", { name: "이름" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^찾기/ })).not.toBeInTheDocument();
  });
});

describe("두 항목 사이의 길", () => {
  const path = () => region("두 항목 사이의 길");
  const second = () => within(path()).getByRole("searchbox", { name: "두 번째 항목" });
  const stepTexts = () => within(path()).getAllByRole("listitem").map((item) => item.textContent);

  it("두 번째 항목을 찾아 고르면 단계마다 이은 것을 보이고 길의 제목으로 초점이 간다", async () => {
    serve();
    const user = await open(writeAddress(NAME.king));
    expect(path()).toHaveTextContent("가장 적은 단계로 이은 길이며, 역사적 순서나 인과가 아닙니다.");

    await user.type(second(), "나래대사");
    await user.click(within(path()).getByRole("link", { name: "인물 나래대사" }));

    await waitFor(() => expect(path()).toHaveTextContent("가온왕에서 나래대사까지 · 2단계"));
    expect(window.location.hash).toBe(writeAddress(NAME.king, NAME.monk));
    expect(document.activeElement).toBe(within(path()).getByRole("heading", { name: "두 항목 사이의 길" }));
    expect(second()).toHaveValue("");
    const steps = stepTexts();
    expect(steps).toHaveLength(2);
    expect(steps[0]).toContain("인물 가온왕→유산 시험용 가온사 삼층석탑");
    expect(steps[0]).toContain("시험용 가온사 삼층석탑의 설명문");
    expect(steps[0]).toContain("가온왕 3년(102)에 나래대사가");
    expect(steps[0]).toContain("설명문: 국가유산청");
    expect(steps[1]).toContain("유산 시험용 가온사 삼층석탑→인물 나래대사");
    expect(path()).not.toHaveTextContent("이어지는 길이 없습니다.");
  });

  it("맞바꾸면 거꾸로 보이고 초점은 그 단추에 남는다. 지우면 입력으로 간다", async () => {
    serve();
    const user = await open(writeAddress(NAME.king, NAME.monk));

    const swap = within(path()).getByRole("button", { name: "두 항목 맞바꾸기" });
    await user.click(swap);
    await waitFor(() => expect(path()).toHaveTextContent("나래대사에서 가온왕까지 · 2단계"));
    expect(window.location.hash).toBe(writeAddress(NAME.monk, NAME.king));
    expect(title()).toHaveTextContent("나래대사");
    expect(document.activeElement).toBe(within(path()).getByRole("button", { name: "두 항목 맞바꾸기" }));

    await user.click(within(path()).getByRole("button", { name: "길 지우기" }));
    await waitFor(() => expect(window.location.hash).toBe(writeAddress(NAME.monk)));
    expect(within(path()).queryByRole("list")).not.toBeInTheDocument();
    await waitFor(() => expect(document.activeElement).toBe(second()));
  });

  it("도형으로 이은 단계는 거리와 겹침을 문장으로 적는다", async () => {
    serve();
    await open(writeAddress(SITE.tomb, SITE.pagoda));

    expect(stepTexts()[0]).toContain("‘시험용 나래 고분’의 지정구역이 ‘시험용 가온사 삼층석탑’의 지정구역 안에 있습니다.");
  });

  it("길이 없는 경우, 같은 항목, 없는 항목을 알린다", async () => {
    serve();
    const user = await open(writeAddress(SITE.pagoda, SITE.rock));
    expect(path()).toHaveTextContent("이어지는 길이 없습니다.");
    expect(within(path()).getByRole("button", { name: "두 항목 맞바꾸기" })).toBeInTheDocument();

    window.location.hash = writeAddress(SITE.pagoda, SITE.pagoda);
    await waitFor(() => expect(path()).toHaveTextContent("같은 항목입니다. 다른 항목을 골라 주세요."));
    expect(within(path()).queryByRole("button", { name: "두 항목 맞바꾸기" })).not.toBeInTheDocument();

    window.location.hash = writeAddress(SITE.pagoda, "person:모르는이");
    await waitFor(() => expect(path()).toHaveTextContent("이 자료에 없는 항목입니다."));
    await user.click(within(path()).getByRole("button", { name: "길 지우기" }));
    await waitFor(() => expect(path()).not.toHaveTextContent("이 자료에 없는 항목입니다."));
  });

  it("제목 아래 단추로 두 번째 항목의 입력으로 갈 수 있다", async () => {
    serve();
    const user = await open(writeAddress(SITE.pagoda));

    await user.click(screen.getByRole("button", { name: "다른 항목까지의 길 찾기" }));
    expect(document.activeElement).toBe(second());
    await user.type(second(), "없는이름");
    expect(within(path()).getByRole("status")).toHaveTextContent("맞는 항목이 없습니다.");
    // 지금 고른 항목은 결과에 넣지 않는다.
    await user.clear(second());
    await user.type(second(), "삼층석탑");
    expect(within(path()).getByRole("status")).toHaveTextContent("맞는 항목이 없습니다.");
  });
});

describe("요청", () => {
  it("관계 자료와 분석 정보는 한 번씩만 받는다", async () => {
    const fetchMock = serve();
    const user = await open(writeAddress(SITE.pagoda));
    await user.click(within(side(/^겹치거나 500m 안의 유산/)).getByTitle("시험용 나래 고분"));
    await waitFor(() => expect(title()).toHaveTextContent("시험용 나래 고분"));

    const requested = fetchMock.mock.calls.map(([input]) => String(input));
    expect(requested.filter((url) => url.includes("/api/v1/graph"))).toHaveLength(1);
    expect(requested.filter((url) => url.includes("/api/v1/meta"))).toHaveLength(1);
  });
});

describe("영어 화면", () => {
  afterEach(() => {
    cleanup();
    setLanguage("ko");
  });

  /** 서버가 이름을 옮긴 영어 응답: 영어 이름과 원래 한국어 이름(`name_ko`) */
  function translated(): GraphResult {
    const base = makeGraphResult();
    return {
      ...base,
      heritage: base.heritage.map((site, at) => ({ ...site, name: `Test site ${at + 1}`, name_ko: site.name })),
      entities: base.entities.map((entity, at) => ({ ...entity, name: `Test name ${at + 1}`, name_ko: entity.name })),
      summary: {
        ...base.summary,
        ambiguous_names: base.summary.ambiguous_names.map((item, at) => ({ ...item, name: `Test common ${at + 1}`, name_ko: item.name })),
      },
    };
  }

  async function openEnglish(hash = "") {
    setLanguage("en");
    serve({ result: translated() });
    window.location.hash = hash;
    render(<GraphScreen />);
    await screen.findByRole("heading", { name: graphMessages.finder.heading });
    return userEvent.setup();
  }

  it("영어 이름 아래에 한국어 이름을 보이고, 근거 문장은 한국어 원문임을 알린다", async () => {
    await openEnglish(writeAddress(SITE.tomb));

    const heading = screen.getByRole("heading", { level: 2, name: /Test site 2/ });
    expect(within(heading).getByText("시험용 나래 고분")).toHaveAttribute("lang", "ko");
    expect(screen.getByText(/쌓았다고 전하는/).closest("p")).toHaveAttribute("lang", "ko");
    expect(screen.getByText("Original text in Korean")).toBeInTheDocument();
    expect(screen.getAllByText("English names are unofficial.")).toHaveLength(1);
    expect(document.title).toBe(graphMessages.documentTitle);
  });

  it("구별할 수 없는 이름에도 원래 한국어 이름을 괄호로 곁들인다", async () => {
    await openEnglish();

    const line = screen.getByText(/Test common 1/);
    expect(line).toHaveTextContent("Test common 1 (가온): 2 times, Test common 2 (나래): 1 time");
    expect(within(line).getByText("가온")).toHaveAttribute("lang", "ko");
  });

  it("영어 이름과 한국어 이름으로 모두 찾는다", async () => {
    const user = await openEnglish();
    const box = screen.getByRole("searchbox", { name: graphMessages.finder.query });
    const first = () =>
      within(screen.getByRole("list", { name: graphMessages.finder.results })).getAllByRole("link")[0]!;

    await user.type(box, "나래 고분");
    expect(first()).toHaveAttribute("title", "Test site 2");

    await user.clear(box);
    await user.type(box, "test SITE 2");
    expect(first()).toHaveAttribute("title", "Test site 2");
  });
});

describe("지도에서 건너온 화면의 방문 기록", () => {
  it("`#`만 바뀐 기록에 화면의 상태를 붙여, 뒤로 가기가 이 화면을 보이게 한다", async () => {
    serve();
    window.history.replaceState({ screen: "graph" }, "");
    render(<GraphScreen />);
    await screen.findByRole("heading", { name: "찾기" });

    window.location.hash = writeAddress(SITE.pagoda);

    await waitFor(() => expect(window.history.state).toEqual({ screen: "graph" }));
    window.history.replaceState(null, "");
  });
});
