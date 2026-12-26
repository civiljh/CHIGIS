/** 지도를 사람처럼 다루는 함수. 지도 객체를 꺼내지 않고 상태 표시줄의 좌표와 축척, 화면의 화소만 쓴다. */
import { expect, type Page } from "@playwright/test";
import {
  canvas,
  coordinateText,
  expectMapState,
  mapContainer,
  scaleDenominator,
  scaleText,
  settledScale,
  type MapState,
} from "../e2e/helpers";
import { decodePng, type Image, type Rgb } from "../e2e/png";

export interface ScreenPoint {
  x: number;
  y: number;
}

export async function openMap(page: Page, state: MapState): Promise<void> {
  await page.goto("/");
  await expectMapState(page, state);
  // 분석 정보를 받아 격자를 칠하기 시작해야 범례가 나온다. 저장해 둔 언어가 없으므로 영어다.
  await expect(page.getByRole("list", { name: "Overall risk legend" })).toBeVisible();
}

/** 화면이 두 번 그려질 때까지 기다린다. 마우스를 옮긴 직후의 좌표를 읽을 때 쓴다. */
async function nextFrames(page: Page): Promise<void> {
  await page.evaluate(() => new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
}

/**
 * 지도 중심의 좌표와 축척. 마우스를 지도 밖(도구 막대)에 두어 상태 표시줄이 커서가 아니라 중심을 적게 한다.
 * 어느 언어의 화면에서나 읽는다.
 */
export async function mapPosition(page: Page): Promise<string> {
  const box = await canvas(page).boundingBox();
  if (!box) throw new Error("지도 캔버스가 보이지 않습니다.");
  await page.mouse.move(box.x + box.width / 2, 20);
  await nextFrames(page);
  const text = await page.getByRole("contentinfo").innerText();
  const coordinates = text.match(/\d+\.\d{5}/g) ?? [];
  expect(coordinates, text).toHaveLength(2);
  return `${coordinates.join(" ")} ${await scaleText(page).innerText()}`;
}

/** 마우스를 (x, y)에 두고 상태 표시줄의 커서 좌표를 읽는다. */
async function pointerAt(page: Page, { x, y }: ScreenPoint): Promise<{ lon: number; lat: number }> {
  await page.mouse.move(x, y);
  await nextFrames(page);
  await expect(coordinateText(page)).toContainText("커서");
  const text = await coordinateText(page).innerText();
  const match = /경도 (\d+\.\d+)\s+위도 (\d+\.\d+)/.exec(text);
  if (!match) throw new Error(`커서 좌표를 읽지 못했습니다: ${text}`);
  return { lon: Number(match[1]), lat: Number(match[2]) };
}

const mercator = (lat: number): number => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

/** 좌표를 화면 위치로 바꾼다. 지도를 움직이거나 지도 칸의 크기가 바뀌면(패널, 그리기 띠) 다시 구해야 한다. */
export type ToScreen = (lon: number, lat: number) => ScreenPoint;

/** 화면의 두 곳에서 상태 표시줄의 커서 좌표를 읽어 지금의 좌표–화면 대응을 구한다. */
export async function calibrate(page: Page): Promise<ToScreen> {
  const box = await canvas(page).boundingBox();
  if (!box) throw new Error("지도 캔버스가 보이지 않습니다.");
  const at = (fx: number, fy: number) => ({ x: Math.round(box.x + box.width * fx), y: Math.round(box.y + box.height * fy) });
  const p = at(0.3, 0.4);
  const q = at(0.7, 0.7);
  const a = await pointerAt(page, p);
  const b = await pointerAt(page, q);
  return (lon, lat) => ({
    x: p.x + ((lon - a.lon) * (q.x - p.x)) / (b.lon - a.lon),
    y: p.y + ((mercator(lat) - mercator(a.lat)) * (q.y - p.y)) / (mercator(b.lat) - mercator(a.lat)),
  });
}

export async function screenPoint(page: Page, lon: number, lat: number): Promise<ScreenPoint> {
  return (await calibrate(page))(lon, lat);
}

/** 지도 칸의 크기가 바뀐 뒤(패널, 그리기 띠) 그림판이 따라 바뀔 때까지 기다린다. */
export async function mapSettled(page: Page): Promise<void> {
  await expect
    .poll(async () => {
      const [outer, inner] = await Promise.all([mapContainer(page).boundingBox(), canvas(page).boundingBox()]);
      return outer && inner ? Math.abs(outer.width - inner.width) + Math.abs(outer.height - inner.height) : -1;
    })
    .toBeLessThanOrEqual(1);
}

/** 그 화면 점을 누르면 지도가 받는지(범례나 알림 같은 다른 요소가 덮고 있지 않은지) */
export async function expectOnMap(page: Page, { x, y }: ScreenPoint): Promise<void> {
  const tag = await page.evaluate(([px, py]) => document.elementFromPoint(px!, py!)?.tagName ?? "없음", [x, y]);
  expect(tag, `(${x}, ${y})`).toBe("CANVAS");
}

/** 그 좌표가 지도 가운데 가까이에 오도록 지도를 끈다. */
export async function centerOn(page: Page, lon: number, lat: number): Promise<void> {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const box = await canvas(page).boundingBox();
    if (!box) throw new Error("지도 캔버스가 보이지 않습니다.");
    const middle = { x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2) };
    const point = await screenPoint(page, lon, lat);
    if (Math.hypot(point.x - middle.x, point.y - middle.y) <= 40) return;
    await expectOnMap(page, point);
    await page.mouse.move(point.x, point.y);
    await page.mouse.down();
    await page.mouse.move(middle.x, middle.y, { steps: 10 });
    // 잠깐 멈췄다가 놓아야 끌던 빠르기로 지도가 더 미끄러지지 않는다.
    await page.waitForTimeout(300);
    await page.mouse.up();
    await settledScale(page);
  }
  throw new Error("지도를 끌어 그 좌표를 가운데로 옮기지 못했습니다.");
}

/** 그 좌표를 마우스 휠로 확대해 축척 분모를 `scaleLimit` 이하로 만들고, 그 좌표의 화면 위치를 돌려준다. */
export async function zoomTo(page: Page, lon: number, lat: number, scaleLimit: number): Promise<ScreenPoint> {
  for (let step = 0; step < 15; step += 1) {
    const scale = await settledScale(page);
    const point = await screenPoint(page, lon, lat);
    if (scale <= scaleLimit) return point;
    await page.mouse.move(point.x, point.y);
    await page.mouse.wheel(0, -400);
    // 휠 확대는 애니메이션이다. 축척이 바뀌기 시작한 것을 본 뒤에, 멈출 때까지는 다음 차례의 settledScale이 기다린다.
    await expect.poll(() => scaleDenominator(page), { message: "마우스 휠로 확대되지 않습니다" }).toBeLessThan(scale);
  }
  throw new Error(`축척 1:${scaleLimit}까지 확대하지 못했습니다.`);
}

/** 지도 가운데 240×240 화소. 마우스를 지도 밖(도구 막대)에 두어 표시가 섞이지 않게 한다. */
export async function centerImage(page: Page): Promise<Image> {
  const box = await canvas(page).boundingBox();
  if (!box) throw new Error("지도 캔버스가 보이지 않습니다.");
  await page.mouse.move(box.x + box.width / 2, 20);
  const size = 240;
  const clip = {
    x: Math.round(box.x + (box.width - size) / 2),
    y: Math.round(box.y + (box.height - size) / 2),
    width: size,
    height: size,
  };
  return decodePng(await page.screenshot({ clip, type: "png" }));
}

/** 크기가 같은 두 그림에서, 빨강·초록·파랑 가운데 하나라도 `tolerance`보다 크게 다른 화소의 비율(0–1) */
export function differentShare(a: Image, b: Image, tolerance: number): number {
  if (a.width !== b.width || a.height !== b.height) throw new Error("그림의 크기가 다릅니다.");
  let different = 0;
  for (let y = 0; y < a.height; y += 1) {
    for (let x = 0; x < a.width; x += 1) {
      const first = a.pixel(x, y);
      const second = b.pixel(x, y);
      const gap = Math.max(Math.abs(first.r - second.r), Math.abs(first.g - second.g), Math.abs(first.b - second.b));
      if (gap > tolerance) different += 1;
    }
  }
  return different / (a.width * a.height);
}

/**
 * 지도 가운데 그림이 세 번 이어 같고 `accept`를 만족할 때까지 기다려 돌려준다. 겹치는 그림은 차츰 나타나고
 * 타일은 늦게 올 수 있어, 한 번 찍은 그림으로는 비교하지 않는다.
 */
export async function settledCenter(
  page: Page,
  message: string,
  accept: (image: Image) => boolean = () => true,
): Promise<Image> {
  let latest: Image | undefined;
  let repeats = 0;
  await expect
    .poll(
      async () => {
        const image = await centerImage(page);
        repeats = latest && differentShare(latest, image, 0) === 0 ? repeats + 1 : 0;
        latest = image;
        return repeats >= 2 && accept(image);
      },
      { message, intervals: [500], timeout: 30_000 },
    )
    .toBe(true);
  return latest!;
}

/** 지도 가운데 240×240 화소의 평균색 */
export async function meanMapColor(page: Page): Promise<Rgb> {
  const image = await centerImage(page);
  const sum = { r: 0, g: 0, b: 0 };
  for (let y = 0; y < image.height; y += 1) {
    for (let x = 0; x < image.width; x += 1) {
      const { r, g, b } = image.pixel(x, y);
      sum.r += r;
      sum.g += g;
      sum.b += b;
    }
  }
  const count = image.width * image.height;
  return { r: Math.round(sum.r / count), g: Math.round(sum.g / count), b: Math.round(sum.b / count) };
}
