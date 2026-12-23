import type { HeritageTypeKey, MetricKey } from "@/lib/api";

/** 지도에 한 번에 하나만 보이는 분석 결과. `none`은 "표시 안 함" */
export type AnalysisViewKind = "risk" | "type" | "environment" | "confidence" | "uncertainty" | "none";

/** classes: 5단계, continuous: 연속 */
export type ColorScale = "classes" | "continuous";

export interface AnalysisView {
  kind: AnalysisViewKind;
  /** `kind`가 `type`일 때 쓰는 유형. 다른 종류에서도 마지막으로 고른 값을 기억한다. */
  heritageType: HeritageTypeKey;
}

export interface ViewSpec {
  /** 격자 타일의 속성 이름 */
  property: "risk" | "confidence" | "uncertainty" | "environment" | HeritageTypeKey;
  /** 색과 등급 경계를 따르는 지표. 유형별 위험도와 환경 유사도는 위험도를 따른다. */
  metric: MetricKey;
  /** 색각 이상에서도 신뢰도와 구별되도록 점무늬를 겹치는지 */
  dotted: boolean;
}

/** 표시 안 함이면 null */
export function viewSpecOf(view: AnalysisView): ViewSpec | null {
  switch (view.kind) {
    case "risk":
      return { property: "risk", metric: "risk", dotted: false };
    case "type":
      return { property: view.heritageType, metric: "risk", dotted: false };
    case "environment":
      return { property: "environment", metric: "risk", dotted: false };
    case "confidence":
      return { property: "confidence", metric: "confidence", dotted: false };
    case "uncertainty":
      return { property: "uncertainty", metric: "uncertainty", dotted: true };
    case "none":
      return null;
  }
}
