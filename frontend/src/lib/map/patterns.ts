/** 지도에 넣는 무늬 그림. 색을 그대로 담은(투명도 미리 곱하지 않은) RGBA 화소다. */
import { UNCERTAINTY_DOTS } from "@/lib/metrics";

export interface PatternImage {
  width: number;
  height: number;
  data: Uint8Array;
}

/** 화면 1px을 2화소로 그려 고해상도 화면에서도 가장자리가 흐리지 않게 한다. `addImage`의 pixelRatio로 넘긴다. */
export const PATTERN_PIXEL_RATIO = 2;

type Rgba = readonly [red: number, green: number, blue: number, alpha: number];

const RGBA_TEXT = /^rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*([\d.]+)\s*\)$/;

function parseRgba(text: string): Rgba {
  const match = RGBA_TEXT.exec(text);
  if (!match) throw new RangeError(`무늬 색 표기를 알 수 없습니다: ${text}`);
  const [, red, green, blue, alpha] = match;
  return [Number(red), Number(green), Number(blue), Math.round(Number(alpha) * 255)];
}

function blankImage(size: number): PatternImage {
  return { width: size, height: size, data: new Uint8Array(size * size * 4) };
}

function setPixel(image: PatternImage, x: number, y: number, [red, green, blue, alpha]: Rgba): void {
  image.data.set([red, green, blue, alpha], (y * image.width + x) * 4);
}

/** 한 칸의 가운데에 점 하나. 가장자리 화소는 점이 덮는 넓이만큼만 진하게 한다. */
export function dotPattern(color: string): PatternImage {
  const [red, green, blue, alpha] = parseRgba(color);
  const size = UNCERTAINTY_DOTS.spacingPx * PATTERN_PIXEL_RATIO;
  const radius = (UNCERTAINTY_DOTS.diameterPx * PATTERN_PIXEL_RATIO) / 2;
  const center = size / 2;
  const image = blankImage(size);
  const samples = 4;
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      let inside = 0;
      for (let sy = 0; sy < samples; sy += 1) {
        for (let sx = 0; sx < samples; sx += 1) {
          const dx = x + (sx + 0.5) / samples - center;
          const dy = y + (sy + 0.5) / samples - center;
          if (dx * dx + dy * dy <= radius * radius) inside += 1;
        }
      }
      if (inside > 0) setPixel(image, x, y, [red, green, blue, Math.round((alpha * inside) / samples ** 2)]);
    }
  }
  return image;
}

/** 분석하지 않은 수면: 옅은 회색 바탕에 45° 빗금. 칸 크기가 빗금 간격의 배수라 이어 붙여도 끊기지 않는다. */
export function hatchPattern(): PatternImage {
  const size = 16;
  const period = 8;
  const lineWidth = 2;
  const background: Rgba = [205, 215, 218, 180];
  const line: Rgba = [108, 122, 128, 230];
  const image = blankImage(size);
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      setPixel(image, x, y, (x + y) % period < lineWidth ? line : background);
    }
  }
  return image;
}
