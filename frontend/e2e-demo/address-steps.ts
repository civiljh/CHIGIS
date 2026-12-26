/**
 * 시연 1-1: 주소로 찾기. 카드의 주소와 고른 격자의 값은 API의 응답과 견주고, 어림의 정도를 적는 문장은 화면 코드를
 * 가져다 쓰지 않고 여기에 적는다. 끝나면 첫 화면으로 되돌린다. 주소 자료를 만들지 않은 자료에서는 찾으면 그렇다고
 * 알리는 것만 보고 건너뛴다.
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { scaleDenominator } from "../e2e/helpers";
import type { AddressSearchResponse } from "../src/lib/api/addresses";
import { cellPanel, expectSummary } from "./cell-panel";
import { mapPosition, mapSettled } from "./map";
import { cellAt, getJson } from "./steps";

/** 경주시청. 가게의 좌표로 "건물 근처"를 아는 주소다. */
const ADDRESS = "양정로 260";

export async function findByAddress(page: Page, request: APIRequestContext): Promise<void> {
  const query = new URLSearchParams({ q: ADDRESS, limit: "10" });
  const found = await getJson<AddressSearchResponse>(request, `/api/v1/addresses/search?${query}`);
  const search = page.getByTestId("map-address-search");
  const field = search.getByRole("textbox", { name: "주소로 찾기", exact: true });
  const start = await mapPosition(page);
  await field.fill(ADDRESS);
  await search.getByRole("button", { name: "찾기", exact: true }).click();

  if (!found.available) {
    await expect(search.getByRole("status")).toContainText("주소 자료를 아직 만들지 않았습니다.");
    await field.press("Escape");
    await expect(search.getByRole("status")).toBeEmpty();
    test.info().annotations.push({
      type: "주소로 찾기 건너뜀",
      description: "1-1단계: 주소 자료를 만들지 않은 자료(available: false)라 찾으면 그렇다고 알리는 것만 확인했습니다.",
    });
    return;
  }

  const [match] = found.matches;
  if (!match) throw new Error(`"${ADDRESS}"을 찾지 못했습니다.`);
  // 대본의 전제: 하나로 정해지고, 가게의 좌표로 아는 건물 근처다.
  const { place } = match;
  expect({ outcome: found.outcome, total: found.total, source: place.source, basis: place.basis }).toEqual({
    outcome: "found",
    total: 1,
    source: "building",
    basis: "shops",
  });
  if (place.lon === null || place.lat === null) throw new Error("건물 근처인데 좌표가 없습니다.");

  const card = search.getByRole("region", { name: "고른 주소", exact: true });
  await expect(card.getByRole("heading", { name: match.road_address, exact: true })).toBeVisible();
  await expect(card.getByText(`지번 ${match.lot_address}`, { exact: true })).toBeVisible();
  // 자리를 얼마나 믿을 수 있는지가 색이 아니라 글자로 보인다.
  await expect(
    card.getByText(
      `이 건물에 있는 가게의 좌표로 찍은 자리입니다. 실제 건물은 대개 원(${place.within_m}m) 안에 있습니다.`,
      { exact: true },
    ),
  ).toBeVisible();
  await expect.poll(() => scaleDenominator(page), { message: "그 주소로 확대해야 합니다" }).toBeLessThan(50_000);

  const cell = await cellAt(request, { lon: place.lon, lat: place.lat });
  expect({
    id: cell.cell_id,
    risk: cell.risk.score,
    confidence: cell.confidence.score,
    uncertainty: cell.uncertainty.score,
  }).toEqual({ id: "100m_E1155700_N1763500", risk: 97.5, confidence: 60, uncertainty: 2.1 });
  const panel = cellPanel(page);
  await expect(panel.getByText(cell.cell_id, { exact: true })).toBeVisible();
  await expectSummary(panel, cell);
  await expect(
    card.getByText("표시한 자리의 격자를 골랐습니다. 건물이 다른 격자에 있으면 지도에서 누르세요.", { exact: true }),
  ).toBeVisible();

  // "지우기"는 카드와 지도의 표시를 지운다. 격자 선택과 확대한 지도는 따로 되돌린다.
  await card.getByRole("button", { name: "지우기", exact: true }).click();
  await expect(card).toHaveCount(0);
  await expect(panel.getByText(cell.cell_id, { exact: true })).toBeVisible();
  await panel.getByRole("button", { name: "선택 해제", exact: true }).click();
  await expect(panel).toBeHidden();
  await mapSettled(page);
  await page.getByRole("button", { name: "전체 보기", exact: true }).click();
  // 다음 단계가 지도 가운데의 색을 보므로 찾기 전의 화면으로 돌아와야 한다.
  await expect.poll(() => mapPosition(page), { message: "찾기 전의 화면으로 돌아와야 합니다" }).toBe(start);
}
