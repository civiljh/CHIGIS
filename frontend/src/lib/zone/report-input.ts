/** 보고서 화면(REP-001)에 넘길 구역 분석 자료 */
import type { PolygonGeometry, ZoneAnalysis, ZoneRequest } from "@/lib/api";
import { isResultCurrent } from "./request";
import { useZoneStore } from "./store";

export interface ZoneReportInput {
  readonly zone: { readonly name: string; readonly geometry: PolygonGeometry };
  readonly request: ZoneRequest;
  readonly analysis: ZoneAnalysis;
}

/** 결과가 없거나 오래됐으면 null. 이름은 지금 이름이다. */
export function reportInputOf(zoneId: string): ZoneReportInput | null {
  const { zones, results } = useZoneStore.getState();
  const zone = zones.find((item) => item.id === zoneId);
  const result = results[zoneId];
  if (!zone || !result || !isResultCurrent(zone, result.request)) return null;
  return {
    zone: { name: zone.name, geometry: zone.geometry },
    request: result.request,
    analysis: result.analysis,
  };
}
