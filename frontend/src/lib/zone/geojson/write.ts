/**
 * 구역을 GeoJSON(RFC 7946)으로 적는다. 속성은 QGIS 속성표에서 바로 읽히도록 한 단계로만 둔다.
 * 분석 결과는 지금 값으로 분석한 것이 있을 때만 넣고, 없으면 항목 자체를 두지 않는다.
 * 숫자는 서버가 준 값을 그대로 쓰며 세 지표를 합친 값은 만들지 않는다.
 */
import type { PolygonGeometry, ZoneAnalysis } from "@/lib/api";
import { DEFAULT_BUFFER_M, parseConditions, type ConditionField, type ConditionForm } from "../conditions";
import { roundCoordinate } from "../geometry";
import { exportFileMessages } from "../messages";
import { exportFileKo } from "../messages.ko";
import { parseNumber } from "../numbers";
import type { ZoneRecord } from "../record";
import { CONDITION_PROPERTIES, EXPORT_SOURCE } from "./properties";

/** 안내 문장의 한국어. 파일에는 쓰는 순간의 언어로 넣는다(`exportFileMessages.notice`). */
export const EXPORT_NOTICE = exportFileKo.notice;
export const EXPORT_MIME_TYPE = "application/geo+json";

type Value = string | number | null;
type Ring = [number, number][];

export interface ExportZone {
  zone: ZoneRecord;
  /** 지금 값으로 분석한 결과. 없거나 오래됐으면 null */
  analysis: ZoneAnalysis | null;
}

export interface ZoneFile {
  text: string;
  /** 입력이 올바르지 않아 비워 둔 조건이 있음 */
  blanked: boolean;
}

/** 첫 점을 기준으로 재야 작은 고리에서도 부호가 오차에 묻히지 않는다. 양수면 시계 반대 방향 */
function signedArea(ring: Ring): number {
  const [x0, y0] = ring[0]!;
  let doubled = 0;
  for (let index = 1; index < ring.length; index += 1) {
    const [x1, y1] = ring[index - 1]!;
    const [x2, y2] = ring[index]!;
    doubled += (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
  }
  return doubled;
}

/** RFC 7946: 바깥 고리는 시계 반대 방향, 구멍은 시계 방향 */
function orient(ring: PolygonGeometry["coordinates"][number], counterClockwise: boolean): Ring {
  const rounded: Ring = ring.map(([lon, lat]) => [roundCoordinate(lon), roundCoordinate(lat)]);
  return signedArea(rounded) > 0 === counterClockwise ? rounded : rounded.reverse();
}

function conditionProperties(form: ConditionForm): { values: Record<string, Value>; blanked: boolean } {
  const parsed = parseConditions(form);
  const errors = parsed.ok ? {} : parsed.errors;
  const number = (field: Exclude<ConditionField, "developmentType">) =>
    errors[field] ? null : (parseNumber(form[field]) ?? null);
  const values: Record<string, Value> = {
    [CONDITION_PROPERTIES.developmentType]: form.developmentType || null,
    [CONDITION_PROPERTIES.buildingArea]: number("buildingArea"),
    [CONDITION_PROPERTIES.infrastructureArea]: number("infrastructureArea"),
    [CONDITION_PROPERTIES.floorsAbove]: number("floorsAbove"),
    [CONDITION_PROPERTIES.floorsBelow]: number("floorsBelow"),
    [CONDITION_PROPERTIES.excavationDepth]: number("excavationDepth"),
    // 주변 거리는 비우면 서버가 기본값을 쓰므로 그 값을 적는다.
    [CONDITION_PROPERTIES.buffer]: errors.buffer ? null : (parseNumber(form.buffer) ?? DEFAULT_BUFFER_M),
  };
  return { values, blanked: Object.keys(errors).some((field) => field !== "developmentType") };
}

function analysisProperties(result: ZoneAnalysis): Record<string, Value> {
  const { analysis, analyzed_at, zone, inside, impact, heritage, limitations } = result;
  return {
    analysis_id: analysis.analysis_id,
    model_version: analysis.model_version,
    data_status: analysis.data_status,
    analyzed_at,
    area_m2: zone.area_m2,
    analyzed_area_m2: zone.analyzed_area_m2,
    risk_mean: inside.risk.mean,
    risk_max: inside.risk.max,
    confidence_mean: inside.confidence.mean,
    confidence_min: inside.confidence.min,
    uncertainty_mean: inside.uncertainty.mean,
    uncertainty_max: inside.uncertainty.max,
    high_risk_area_m2: impact.high_risk_area_m2,
    // 지정구역과 보호구역이 함께 겹치는 유산은 항목이 둘이다. 서버의 확인 문장처럼 유산의 수로 센다.
    overlapping_heritage_count: new Set(heritage.overlaps.map((item) => item.code)).size,
    limitations: limitations.join(" "),
    notice: exportFileMessages.notice,
  };
}

export function buildZoneFile(items: readonly ExportZone[]): ZoneFile {
  let blanked = false;
  const features = items.map(({ zone, analysis }) => {
    const conditions = conditionProperties(zone.form);
    blanked ||= conditions.blanked;
    return {
      type: "Feature",
      properties: {
        name: zone.name,
        source: EXPORT_SOURCE,
        ...conditions.values,
        ...(analysis ? analysisProperties(analysis) : {}),
      },
      geometry: {
        type: "Polygon",
        coordinates: zone.geometry.coordinates.map((ring, index) => orient(ring, index === 0)),
      },
    };
  });
  return { text: JSON.stringify({ type: "FeatureCollection", features }), blanked };
}

const koreaDate = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** 파일 이름에는 날짜만 넣는다(구역 이름과 위치를 넣지 않는다). 한국 시간의 날짜다. */
export function exportFileName(now: Date): string {
  const parts = koreaDate.formatToParts(now);
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value;
  return `chigis-zones-${part("year")}-${part("month")}-${part("day")}.geojson`;
}
