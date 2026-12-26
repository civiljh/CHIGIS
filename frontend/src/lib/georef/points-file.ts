/**
 * 고친 기준점을 QGIS의 `.points` 파일로 만든다. 형식은 QGIS 원본 코드에서 확인한 것이며,
 * 실제 QGIS에서 열어 확인하지는 않았다.
 */
import type { PixelPair } from "@/lib/api/georef";
import type { EditPoint, SheetEdit } from "./edit";
import { webMercator } from "./geo";

export const POINTS_HEADER = "#CRS: EPSG:3857\nmapX,mapY,sourceX,sourceY,enable,dX,dY,residual";
export const POINTS_MIME_TYPE = "text/plain;charset=utf-8";

/** 같은 이름의 원본 그림 옆에 두면 QGIS가 함께 읽는 이름 */
export const pointsFileName = (sheet: string): string => `${sheet}.jpg.points`;

/** -0.0이 "-0.0"으로 적히지 않게 */
const fixed = (value: number, digits: number): string => (Math.round(value * 10 ** digits) / 10 ** digits + 0).toFixed(digits);

/** 우리 화소는 정수가 화소의 가운데이고 QGIS는 모서리다. y는 아래로 늘어나므로 부호를 바꾼다. */
function line(point: EditPoint, pixel: PixelPair): string {
  const [x, y] = webMercator(point.target);
  return [
    fixed(x, 3),
    fixed(y, 3),
    fixed(pixel[0] + 0.5, 1),
    fixed(-(pixel[1] + 0.5), 1),
    point.enabled ? "1" : "0",
    "0",
    "0",
    "0",
  ].join(",");
}

export interface PointsFile {
  /** 화소를 아직 모르는 점이 있으면 파일을 만들지 않고 그 점들을 알린다. */
  missing: readonly EditPoint[];
  text: string | null;
}

/** 점의 화소: 자동 기준점은 가진 것, 더한 점은 다시 계산한 답에서 얻은 것(`fitted`) */
export function pointsFile(edit: SheetEdit, fitted: Readonly<Record<string, PixelPair>>): PointsFile {
  const pixelOf = (point: EditPoint): PixelPair | null => point.pixel ?? fitted[point.key] ?? null;
  const missing = edit.points.filter((point) => pixelOf(point) === null);
  if (missing.length > 0) return { missing, text: null };
  const lines = edit.points.map((point) => line(point, pixelOf(point)!));
  return { missing, text: `${[POINTS_HEADER, ...lines].join("\n")}\n` };
}
