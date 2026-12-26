/** 보고서에 넣는 지도 그림의 크기, 범위, 축척 막대. 지도를 다루지 않는 순수한 함수다. */
import type { Bounds } from "@/lib/api";
import { reportMessages } from "./messages";

/**
 * 그림의 크기(CSS px)와 화소 배율. 너비 680px는 A4 좌우 여백 15mm를 뺀 본문 너비(180mm)와 같다.
 * `scaleMaxWidth`는 축척 막대의 가장 긴 길이, `padding`은 범위 둘레에 남기는 여백(px)이다.
 */
export const MAP_PICTURE = {
  width: 680,
  height: 440,
  pixelRatio: 2,
  maxZoom: 16,
  padding: 16,
  scaleMaxWidth: 160,
} as const;

const METERS_PER_DEGREE = 111_320;

/**
 * 구역의 둘레 상자에 분석한 주변 거리만큼 더한 범위. 그림에 보이는 범위만 정하므로
 * 위도 1도의 길이를 상수로 둔 근사로 충분하다(면적과 거리는 서버가 투영 좌표로 계산한다).
 */
export function pictureBounds(
  [west, south, east, north]: Bounds,
  bufferM: number,
): [[number, number], [number, number]] {
  const latitude = bufferM / METERS_PER_DEGREE;
  const longitude = latitude / Math.cos((((south + north) / 2) * Math.PI) / 180);
  return [
    [west - longitude, south - latitude],
    [east + longitude, north + latitude],
  ];
}

export interface ScaleBar {
  label: string;
  /** 막대의 길이. 그림 너비에 대한 비율(%)이라 그림이 줄어들어도 맞는다. */
  percent: number;
}

/** `metersAtMax`는 그림에서 `scaleMaxWidth`만큼 떨어진 두 점 사이의 거리다. 그 안의 1·2·5 단위 길이를 적는다. */
export function scaleBar(metersAtMax: number): ScaleBar {
  if (!Number.isFinite(metersAtMax) || metersAtMax <= 0) {
    throw new RangeError("축척 막대에 쓸 거리는 0보다 큰 숫자여야 합니다.");
  }
  const unit = 10 ** Math.floor(Math.log10(metersAtMax));
  const step = [5, 2, 1].find((factor) => factor * unit <= metersAtMax) ?? 1;
  const meters = step * unit;
  return {
    label: meters >= 1000 ? reportMessages.map.scaleKilometers(meters / 1000) : reportMessages.map.scaleMeters(meters),
    percent: (MAP_PICTURE.scaleMaxWidth * (meters / metersAtMax) * 100) / MAP_PICTURE.width,
  };
}
