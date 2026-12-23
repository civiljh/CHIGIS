/**
 * 구역 비교 화면의 문구. 결과 화면에도 있는 이름과 값의 말은 `zoneMessages`의 것을 그대로 가리킨다.
 * 순위, 추천, 합친 점수, 판단으로 읽히는 말은 두지 않는다. 서버가 만든 문장은 여기에 두지 않고 그대로 보인다.
 */
import { messages } from "@/lib/messages.ko";
import { zoneMessages } from "@/lib/zone/messages.ko";

const result = zoneMessages.result;
const conditions = zoneMessages.conditions;

export const compareMessages = {
  button: "구역 비교",
  needTwo: "분석한 구역이 둘 이상이면 비교할 수 있습니다",
  title: "구역 비교",
  close: messages.panel.close,

  picker: {
    legend: (max: number) => `비교할 구역(${max}개까지)`,
    full: (max: number) => `${max}개까지`,
    notAnalyzed: "아직 분석하지 않음",
    stale: "값이 바뀌어 다시 분석해야 함",
    otherAnalysis: "다른 분석 결과로 계산함. 다시 분석하세요.",
  },

  /** 이름이 같은 구역은 목록의 순서를 붙여 구별한다. */
  numberedName: (name: string, order: number) => `${name} (목록 ${order}번째)`,

  pickTwo: "비교할 구역을 둘 이상 고르세요",
  oneMore: "비교할 구역을 하나 더 고르세요",

  notices: {
    conditions: "주변 거리나 개발 조건이 서로 다릅니다. 같은 조건에서 비교하려면 조건을 맞추고 다시 분석하세요.",
    area: "면적이 크게 달라 비율만으로 비교하기 어렵습니다. 면적과 함께 보세요.",
  },

  disclaimer:
    "숫자를 나란히 놓은 것이며 어느 구역이 개발에 더 알맞다는 뜻이 아닙니다. 위험도가 낮아도 유적이 없다는 뜻이 아닙니다.",
  analysisId: (id: string) => `${result.analysisIdRow} ${id}`,
  analyzedOn: (dates: string) => `분석한 날짜 ${dates}`,
  caption: (names: string) => `분석한 구역 비교: ${names}`,

  groups: {
    zone: result.zoneHeading,
    risk: result.riskHeading,
    confidence: result.confidenceHeading,
    uncertainty: result.uncertaintyHeading,
    heritage: result.heritageHeading,
    impact: "개발 영향",
    checks: result.checksHeading,
    opinion: result.recommendationTitle,
  },

  /** 묶음 이름 아래에 적는 읽는 법 */
  riskHint: "점수는 경주시 안의 순위(0–100)입니다.",

  rows: {
    area: result.areaRow,
    analyzedShare: "분석한 비율",
    developmentType: conditions.type,
    buildingArea: "건축면적",
    infrastructureArea: "도로·기반시설 면적",
    floorsAbove: conditions.floorsAbove,
    floorsBelow: conditions.floorsBelow,
    depth: "굴착 깊이",
    buffer: "주변 거리",
    warnings: "주의 문장",
    classes: "등급별 면적 비율",
    highShare: "‘높음’ 이상 비율",
    mean: result.mean,
    max: result.highest,
    lowest: result.lowestValue,
    highest: result.highestValue,
    typeRisk: (name: string) => `${name} 위험도`,
    overlaps: result.overlapsHeading,
    nearby: "주변의 지정·보호구역(겹치는 것 제외)",
    nearest: "가장 가까운 유산까지 거리",
    excavation: result.excavationRow,
    highArea: result.highAreaRow,
    overlapRange: result.overlapRangeRow,
    opinion: "의견",
  },

  values: {
    notEntered: "입력 안 함",
    none: result.none,
    floors: (count: string) => `${count}층`,
    meters: (value: string) => `${value}m`,
    meanMax: (mean: string, max: string) => `${result.mean} ${mean} · ${result.highest} ${max}`,
    count: (count: string) => `${count}개`,
    nearbyCount: (distance: string, count: string) => `${result.nearbyHeading(distance)} ${count}개`,
    withKind: (name: string, kind: string) => `${name}(${kind})`,
  },

  /** 화면 낭독기가 등급 목록을 부르는 이름 */
  shareLabel: (name: string, metric: string) => `${name} ${metric} 등급별 면적 비율`,
} as const;
