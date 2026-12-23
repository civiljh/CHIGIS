/** 격자 타일의 값을 색으로 바꾸는 MapLibre 식. 경계는 분석 정보의 등급에서 온다. */
import type { ExpressionSpecification } from "maplibre-gl";
import type { LevelClass } from "@/lib/api";
import type { Palette } from "@/lib/metrics";

const TRANSPARENT = "rgba(0, 0, 0, 0)";

function ascending(classes: readonly LevelClass[]): LevelClass[] {
  return [...classes].sort((a, b) => a.min - b.min);
}

/** 값이 없는 격자는 가장 낮은 색으로 보이면 안 되므로 칠하지 않는다. */
function whenPresent(property: string, expression: unknown[]): ExpressionSpecification {
  return ["case", ["has", property], expression, TRANSPARENT] as unknown as ExpressionSpecification;
}

/** 5단계: 경계값은 위 등급에 속한다(`step`은 경계값부터 다음 색을 쓴다). */
export function classColorExpression(
  property: string,
  classes: readonly LevelClass[],
  palette: Palette,
): ExpressionSpecification {
  const [first, ...rest] = ascending(classes);
  if (first === undefined) throw new RangeError("등급이 없습니다.");
  return whenPresent(property, [
    "step",
    ["get", property],
    palette[first.level - 1],
    ...rest.flatMap((item) => [item.min, palette[item.level - 1]]),
  ]);
}

/** 연속: 각 등급의 가운데 값에 그 등급의 색을 두고 사이를 섞는다. */
export function continuousColorExpression(
  property: string,
  classes: readonly LevelClass[],
  palette: Palette,
): ExpressionSpecification {
  if (classes.length === 0) throw new RangeError("등급이 없습니다.");
  return whenPresent(property, [
    "interpolate",
    ["linear"],
    ["get", property],
    ...ascending(classes).flatMap((item) => [(item.min + item.max) / 2, palette[item.level - 1]]),
  ]);
}
