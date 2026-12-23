/**
 * 마우스의 화면 위치와 지도 그림판의 좌표를 오간다. 마우스를 움직이지 않아도 패널을 여닫으면 지도 칸이 줄거나 옮겨진다.
 * 그때 같은 자리를 다시 찾을 수 있게, 그림판 기준인 지도 사건의 `point`가 아니라 화면 위치를 기억한다.
 */
import type { Map as MapLibreMap } from "maplibre-gl";

/** 브라우저 화면(뷰포트) 기준의 위치 */
export interface ScreenSpot {
  x: number;
  y: number;
}

export function screenSpot(map: MapLibreMap, point: { x: number; y: number }): ScreenSpot {
  const box = map.getCanvas().getBoundingClientRect();
  return { x: box.left + point.x, y: box.top + point.y };
}

/** 화면 위치의 그림판 기준 좌표. 지금의 그림판 밖이면 `null` */
export function canvasPoint(map: MapLibreMap, spot: ScreenSpot): [x: number, y: number] | null {
  const box = map.getCanvas().getBoundingClientRect();
  const x = spot.x - box.left;
  const y = spot.y - box.top;
  return x >= 0 && y >= 0 && x < box.width && y < box.height ? [x, y] : null;
}
