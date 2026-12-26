/**
 * 위치 그림에 쓰는 경주시 경계(`meta.layers.boundary.url`의 GeoJSON). 선의 좌표만 꺼내 쓴다.
 * 배경지도 없이 그리므로 경도에 cos(위도)를 곱해 모양을 맞춘다.
 */
import type { RequestOptions } from "@/lib/api";
import { request } from "@/lib/api/client";
import { fail, list, object, oneOf, anything, type Check } from "@/lib/api/validate";

export type Position = readonly [lon: number, lat: number];
export type Line = readonly Position[];

const position: Check<Position> = (value, path) => {
  const [lon, lat] = Array.isArray(value) ? (value as unknown[]) : fail(path);
  return typeof lon === "number" && typeof lat === "number" && Number.isFinite(lon) && Number.isFinite(lat)
    ? [lon, lat]
    : fail(path);
};

/** 좌표를 `[경도, 위도]`만 남긴 목록으로 만든다. */
const line: Check<Line> = (value, path) =>
  Array.isArray(value) && value.length >= 2 ? value.map((item, at) => position(item, `${path}[${at}]`)) : fail(path);

const geometry = object({ type: oneOf("LineString", "MultiLineString", "Polygon", "MultiPolygon"), coordinates: anything });

function linesOf(value: ReturnType<typeof geometry>, path: string): Line[] {
  const at = `${path}.coordinates`;
  if (value.type === "LineString") return [line(value.coordinates, at)];
  const lists = (items: unknown, where: string): Line[] =>
    Array.isArray(items) ? items.map((item, index) => line(item, `${where}[${index}]`)) : fail(where);
  if (value.type === "MultiPolygon") {
    return Array.isArray(value.coordinates)
      ? value.coordinates.flatMap((polygon, index) => lists(polygon, `${at}[${index}]`))
      : fail(at);
  }
  return lists(value.coordinates, at);
}

const collection = object({ features: list(object({ geometry })) });

/** 선이 하나도 없으면 그릴 것이 없으므로 형식 오류다. */
export const checkBoundary: Check<readonly Line[]> = (value, path) => {
  const { features } = collection(value, path);
  const lines = features.flatMap((feature, at) => linesOf(feature.geometry, `features[${at}].geometry`));
  return lines.length > 0 ? lines : fail(path ? `${path}.features` : "features");
};

export function getBoundary(url: string, options?: RequestOptions): Promise<readonly Line[]> {
  return request({ url, check: checkBoundary, timeoutMs: 20_000 }, options);
}

export interface Frame {
  width: number;
  height: number;
  point: (lon: number, lat: number) => { x: number; y: number };
}

const MARGIN = 14;

/** 선 전체가 폭 `width`에 들어가는 좌표 틀. 이어진 유산에 맞춰 확대하지 않고 늘 시 전체를 보인다. */
export function frameOf(lines: readonly Line[], width = 1000): Frame {
  const lons = lines.flatMap((item) => item.map(([lon]) => lon));
  const lats = lines.flatMap((item) => item.map(([, lat]) => lat));
  const [west, east] = [Math.min(...lons), Math.max(...lons)];
  const [south, north] = [Math.min(...lats), Math.max(...lats)];
  const shrink = Math.cos((((south + north) / 2) * Math.PI) / 180);
  const scale = (width - 2 * MARGIN) / ((east - west) * shrink);
  return {
    width,
    height: (north - south) * scale + 2 * MARGIN,
    point: (lon, lat) => ({ x: MARGIN + (lon - west) * shrink * scale, y: MARGIN + (north - lat) * scale }),
  };
}
