/** 그린 구역 가운데 얼마를 분석했는지. 구역 화면과 보고서가 같은 함수를 쓴다. */
import type { ZoneInfo } from "@/lib/api";
import { zoneMessages } from "./messages";

export interface AnalyzedShare {
  /** "100%", "49.9%", "0.1% 미만" */
  percent: string;
  /** 일부만 분석했을 때의 문장. 전부 분석했으면 null */
  sentence: string | null;
  /** 분석한 것이 절반이 안 되면 요약 의견의 제목을 바꿀 말. 아니면 null */
  heading: string | null;
}

type AreaFields = Pick<ZoneInfo, "area_m2" | "analyzed_area_m2" | "excluded_area_m2" | "outside_area_m2">;

export function analyzedShare(zone: AreaFields): AnalyzedShare {
  // 뺀 면적과 밖의 면적이 모두 0일 때만 100%다. 면적이 반올림돼 있어 비율만 보면 100%가 될 수 있다.
  if (zone.excluded_area_m2 === 0 && zone.outside_area_m2 === 0) {
    return { percent: "100%", sentence: null, heading: null };
  }

  // 0.1㎡ 단위의 정수로 바꿔 계산하면 버림이 부동소수점 오차에 흔들리지 않는다.
  const analyzed = Math.max(0, Math.round(zone.analyzed_area_m2 * 10));
  const total = Math.max(1, Math.round(zone.area_m2 * 10));
  const perMille = Math.min(999, Math.floor((analyzed * 1000) / total));

  const percent =
    perMille === 0 && analyzed > 0 ? zoneMessages.result.underTenthPercent : `${(perMille / 10).toFixed(1)}%`;
  return {
    percent,
    sentence: zoneMessages.result.analyzedSentence(percent),
    heading: analyzed * 2 < total ? zoneMessages.result.partialTitle : null,
  };
}
