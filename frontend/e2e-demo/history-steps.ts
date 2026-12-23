/**
 * 시연 4: 옛 지형도를 지금 지도 위에 겹쳐 본다. 화면이 적는 수와 출처는 `GET /api/v1/history-map`의 응답과
 * 견주고, 그림은 지도 가운데의 화소로 견준다. 과거 지도를 만들지 않은 자료에서는 묶음이 없는 것만 보고
 * 건너뛴다.
 */
import { expect, test, type APIRequestContext, type Page, type Request } from "@playwright/test";
import { scaleDenominator } from "../e2e/helpers";
import type { Image } from "../e2e/png";
import type { HistoryMap, HistoryMapResponse } from "../src/lib/api";
import { distanceText, percentText } from "./format";
import { differentShare, settledCenter, zoomTo } from "./map";
import { getJson, layersPanel } from "./steps";

/** 보문호 쪽 */
const BOMUN = { lon: 129.2835, lat: 35.8425 };
/** 대본의 "1:25,000 안팎". 휠 확대는 한 번에 약 1.4배라, 이 값 이하가 되는 첫 축척을 쓴다. */
const HISTORY_SCALE = 30_000;

/** 화소의 빨강·초록·파랑 가운데 하나가 이보다 크게 달라지면 다른 화소로 센다 */
const COLOR_GAP = 24;
/** 분석 색과 과거 지도가 그림을 바꿨다고 보는 다른 화소의 비율. 옛 지도는 선과 글자가 있다. */
const CHANGED_SHARE = 0.05;
/** 같은 그림이라고 보는 다른 화소의 비율 */
const SAME_SHARE = 0.001;

const changed = (from: Image) => (image: Image) => differentShare(from, image, COLOR_GAP) > CHANGED_SHARE;
const unchanged = (from: Image) => (image: Image) => differentShare(from, image, COLOR_GAP) < SAME_SHARE;

/** 과거 지도 타일 요청을 모은다. 켜기 전에 요청이 없었는지 알 수 있게 화면을 열기 전부터 듣는다. */
export function watchHistoryTiles(page: Page): Request[] {
  const requests: Request[] = [];
  page.on("request", (sent) => {
    if (new URL(sent.url()).pathname === "/tiles/history.pmtiles") requests.push(sent);
  });
  return requests;
}

/** 타일 요청이 하나 이상이고 모두 받아졌다. */
async function expectTilesReceived(requests: readonly Request[]): Promise<void> {
  await expect
    .poll(
      async () => {
        const statuses = await Promise.all(requests.map(async (sent) => (await sent.response())?.status() ?? 0));
        return statuses.length > 0 && statuses.every((status) => status === 200 || status === 206)
          ? "받음"
          : JSON.stringify(statuses);
      },
      { message: "과거 지도를 켜면 타일을 받아야 합니다" },
    )
    .toBe("받음");
}

/** 4. 과거 지도를 켜고 불투명도를 바꿔 본 뒤 끈다. 끝나면 과거 지도는 꺼져 있고 종합 위험도가 칠해져 있다. */
export async function overlayHistoryMap(page: Page, request: APIRequestContext, tileRequests: readonly Request[]): Promise<void> {
  const { available, map } = await getJson<HistoryMapResponse>(request, "/api/v1/history-map");
  const panel = layersPanel(page);
  const group = panel.getByRole("group", { name: "과거 지도", exact: true });
  if (!available) {
    // 패널이 그려지기 전이라 묶음이 없는 것으로 보지 않게, 패널이 있는지 먼저 본다.
    await expect(panel.getByRole("group", { name: "배경지도" })).toBeVisible();
    await expect(group).toHaveCount(0);
    expect(tileRequests).toHaveLength(0);
    test.info().annotations.push({
      type: "과거 지도 건너뜀",
      description: "4단계: 과거 지도를 만들지 않은 자료(available: false)라 묶음이 없는 것만 확인했습니다.",
    });
    return;
  }
  if (!map) throw new Error("과거 지도 응답에 available이 true인데 map이 없습니다.");
  await compareOnMap(page, map, tileRequests);
}

async function compareOnMap(page: Page, map: HistoryMap, tileRequests: readonly Request[]): Promise<void> {
  const panel = layersPanel(page);
  const group = panel.getByRole("group", { name: "과거 지도", exact: true });
  const choose = (name: string) => panel.getByRole("radio", { name, exact: true }).check();
  const [credit] = map.attribution;
  if (credit === undefined) throw new Error("과거 지도 응답에 출처가 없습니다.");
  const attribution = page.locator(".maplibregl-ctrl-attrib");

  await page.getByRole("button", { name: "전체 보기", exact: true }).click();
  await expect.poll(() => scaleDenominator(page)).toBeGreaterThan(100_000);
  await zoomTo(page, BOMUN.lon, BOMUN.lat, HISTORY_SCALE);

  const withRisk = await settledCenter(page, "종합 위험도가 칠해진 지도");
  await choose("표시 안 함");
  await settledCenter(page, "'표시 안 함'이면 분석 색이 사라져야 합니다", changed(withRisk));

  const { median_m, max_m } = map.position_check;
  await expect(
    group.getByText(
      `위치 차이는 보통 ${distanceText(median_m)}(최대 ${distanceText(max_m)})이며, ` +
        `분석한 땅의 ${percentText(map.land_covered_percent)}를 덮습니다.`,
      { exact: true },
    ),
  ).toBeVisible();
  await expect(attribution.getByText(credit)).toBeHidden();
  expect(tileRequests, "켜기 전에는 과거 지도 타일을 요청하지 않습니다").toHaveLength(0);

  await group.getByRole("checkbox").check();
  await expectTilesReceived(tileRequests);
  await expect(attribution.getByText(credit)).toBeVisible();

  const opacity = page.getByRole("slider", { name: "과거 지도 불투명도" });
  await opacity.fill("0");
  const transparent = await settledCenter(page, "불투명도 0%의 지도");
  await opacity.fill("100");
  await settledCenter(page, "불투명도 100%에서는 옛 지도가 보여야 합니다", changed(transparent));
  await expect(group).not.toContainText("받지 못했습니다");

  // 100%에서 바로 끈다. 0%를 거치면 끄기가 아무 일도 하지 않아도 같은 그림이 된다.
  await group.getByRole("checkbox").uncheck();
  await settledCenter(page, "끄면 0%일 때의 그림으로 돌아와야 합니다", unchanged(transparent));

  await choose("종합 위험도");
  await expect(page.getByRole("list", { name: "종합 위험도 범례" })).toBeVisible();
  await settledCenter(page, "처음과 같이 종합 위험도가 칠해져야 합니다", unchanged(withRisk));
  await expect(group.getByRole("checkbox")).not.toBeChecked();
}
