/**
 * 덧붙임: 3-1에서 연 첨성대 격자를 다시 고르고, 겹치는 "경주 첨성대"의 "관계 찾아보기"로 관계 화면을 같은 창에서 연다.
 * 가운데 유산의 이름과 선의 뜻(거리·겹침은 도형으로 계산, 글의 언급은 설명문의 원문)을 GET /api/v1/graph의 응답과
 * 견주고 지도로 돌아온다. 관계 자료를 만들지 않은 자료에서는 링크가 없는 것만 보고 건너뛴다.
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { Features } from "../src/lib/api/features";
import type { GraphResponse, GraphResult } from "../src/lib/api/graph";
import { distanceText } from "./format";
import { HIGH_CELL, cellAt, chooseCell, getJson } from "./steps";

const SITE = "경주 첨성대";

/** 계산 방법을 적는 말. PostGIS 없이 만든 자료도 있다. */
function methodText({ method, verified }: GraphResult["spatial"]): string {
  if (verified) return "PostGIS와 Shapely로 함께 확인함";
  return method === "shapely" ? "Shapely로 계산함" : "PostGIS로 계산함(Shapely와 비교하지 않음)";
}

/** 대본이 말하는 전제: 설명문에 선덕여왕 하나, 500m 안의 유산 13곳이고 겹치는 구역은 없다. */
function factsOf(result: GraphResult, code: string) {
  const relations = result.relations.filter((relation) => relation.a === code || relation.b === code);
  const nameOf = new Map(result.entities.map((entity) => [entity.id, entity.name]));
  const siteOf = new Map(result.heritage.map((site) => [site.code, site.name]));
  return {
    names: result.mentions.filter((mention) => mention.heritage === code).map((mention) => nameOf.get(mention.entity)),
    neighbors: new Set(relations.map((relation) => (relation.a === code ? relation.b : relation.a))).size,
    kinds: [...new Set(relations.map((relation) => relation.kind))],
    distanceTo: (name: string): number => {
      const found = relations.find((relation) => siteOf.get(relation.a === code ? relation.b : relation.a) === name);
      if (found?.value == null) throw new Error(`"${name}"까지의 거리가 없습니다.`);
      return found.value;
    },
  };
}

export async function exploreRelations(page: Page, request: APIRequestContext): Promise<void> {
  const features = await getJson<Features>(request, "/api/v1/features");
  const cell = await cellAt(request, HIGH_CELL);
  const panel = await chooseCell(page, cell);
  const notice = panel.getByRole("note").filter({ hasText: "지정·보호구역과 겹칩니다" });
  await expect(notice).toContainText(SITE);

  if (features.graph === "missing") {
    await expect(notice.getByRole("link")).toHaveCount(0);
    test.info().annotations.push({
      type: "유산의 관계 건너뜀",
      description: "덧붙임: 관계 자료를 만들지 않은 자료(graph: missing)라 링크가 없는 것만 확인했습니다.",
    });
    return;
  }

  const code = cell.heritage.overlaps.find((item) => item.name === SITE)?.code;
  if (!code) throw new Error(`첨성대 격자와 겹치는 지정유산에 "${SITE}"가 없습니다.`);
  const { result } = await getJson<GraphResponse>(request, "/api/v1/graph");
  if (!result) throw new Error("관계 자료의 응답이 비어 있습니다.");
  const facts = factsOf(result, code);
  expect({ names: facts.names, neighbors: facts.neighbors, kinds: facts.kinds }).toEqual({
    names: ["선덕여왕"],
    neighbors: 13,
    kinds: ["near"],
  });
  const [sentence] = result.sentences[code] ?? [];
  if (!sentence) throw new Error(`"${SITE}"의 근거 문장이 없습니다.`);

  await notice.getByRole("link", { name: `${SITE} 관계 찾아보기`, exact: true }).click();
  const graph = page;
  await expect(graph.locator("html")).toHaveAttribute("lang", "ko");
  await expect(graph.getByRole("heading", { level: 1, name: "유산의 관계 찾아보기", exact: true })).toBeVisible();
  await expect(graph).toHaveURL(new RegExp(`/graph/#id=${code}$`));
  expect(page.context().pages()).toHaveLength(1);
  await expect(
    graph.getByText("선은 이름이 나오거나 가깝다는 뜻입니다. 역사적 관계나 같은 시기를 증명하지 않습니다.", { exact: true }),
  ).toBeVisible();

  // 가운데 고른 유산. 화면 낭독기에는 이름 앞에 종류("유산")를 읽어 준다.
  const view = graph.getByRole("article", { name: `유산 ${SITE}`, exact: true });
  await expect(view.getByRole("heading", { level: 2, name: `유산 ${SITE}`, exact: true })).toBeVisible();
  await expect(view).toContainText("유산 · 국보 · 생활·생산·기타 · 신라시대");

  // 선의 뜻: 왼쪽은 설명문에 나온 이름(실선), 오른쪽은 도형으로 잰 가까운 유산(점선)
  const figure = view.getByRole("region", { name: "관계 그림", exact: true });
  const names = figure.getByRole("list", { name: "설명문·이름에 나오는 이름 1개", exact: true });
  await expect(names.getByRole("listitem")).toHaveCount(1);
  await expect(names.getByRole("listitem")).toContainText("선덕여왕");
  const nearby = figure.getByRole("list", { name: "겹치거나 500m 안의 유산 13곳", exact: true });
  // 가까운 순서라 첫 줄은 구역이 맞닿은 곳(거리 0)이다.
  await expect(nearby.getByRole("listitem").first()).toContainText("경주 동부 사적지대");
  await expect(nearby.getByRole("listitem").first()).toContainText("맞닿음");
  await expect(nearby.getByRole("listitem").filter({ hasText: "경주 월성" })).toContainText(
    distanceText(facts.distanceTo("경주 월성")),
  );
  await expect(figure.getByRole("list", { name: "그림 읽는 법", exact: true }).getByRole("listitem")).toHaveText([
    "실선: 설명문이나 유산 이름에 나옴",
    "점선: 500m 안",
  ]);

  // 글의 언급은 설명문의 원문 그대로, 거리·겹침은 계산 방법을 적는다.
  const evidence = view.getByRole("region", { name: "근거 문장", exact: true });
  await expect(evidence).toContainText(sentence);
  await expect(evidence).toContainText("설명문: 국가유산청");
  const reading = graph.getByRole("region", { name: "읽는 법과 한계", exact: true });
  await expect(
    reading.getByText("거리와 넓이는 지정·보호구역 도형에서 EPSG:5179로 잰 값입니다.", { exact: true }),
  ).toBeVisible();
  await expect(reading).toContainText(methodText(result.spatial));

  await graph.getByRole("link", { name: "지도로 돌아가기", exact: true }).click();
  await expect(panel).toBeVisible();
  await expect(notice).toContainText(SITE);
}
