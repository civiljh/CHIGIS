/** 내보낸 파일의 properties 이름. 가져올 때 조건을 되살리는 데 같은 이름을 쓴다. */
import type { ConditionField } from "../conditions";

/** 이 화면에서 내보낸 파일을 알아보는 `source` 값 */
export const EXPORT_SOURCE = "CHIGIS";

export const CONDITION_PROPERTIES = {
  developmentType: "development_type",
  buildingArea: "building_area_m2",
  infrastructureArea: "infrastructure_area_m2",
  floorsAbove: "floors_above",
  floorsBelow: "floors_below",
  excavationDepth: "excavation_depth_m",
  buffer: "buffer_m",
} as const satisfies Record<ConditionField, string>;
