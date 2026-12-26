/**
 * 구역 비교 화면의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다.
 * 결과 화면에도 있는 이름과 값의 말은 `zoneEn`의 것을 그대로 가리킨다.
 */
import type { Shape } from "@/lib/i18n/localized";
import { zoneEn } from "@/lib/zone/messages.en";
import { plural } from "@/lib/zone/plural";
import type { compareKo } from "./messages.ko";

const result = zoneEn.result;
const conditions = zoneEn.conditions;

export const compareEn: Shape<typeof compareKo> = {
  button: "Compare zones",
  needTwo: "You can compare once two or more zones have been analyzed",
  title: "Compare zones",
  close: "Close",

  picker: {
    legend: (max: number) => `Zones to compare (up to ${max})`,
    full: (max: number) => `Up to ${max}`,
    notAnalyzed: "Not analyzed yet",
    stale: "Values changed, so analyze it again",
    otherAnalysis: "Calculated from a different analysis result. Analyze again.",
  },

  numberedName: (name: string, order: number) => `${name} (list position ${order})`,

  pickTwo: "Choose two or more zones to compare",
  oneMore: "Choose one more zone to compare",

  notices: {
    conditions:
      "The surrounding distances or development conditions differ. To compare under the same conditions, make them match and analyze again.",
    area: "The areas differ greatly, so shares alone are hard to compare. Look at them together with the areas.",
  },

  disclaimer:
    "The numbers are only placed side by side. This does not mean that any zone is better suited for development. Low risk does not mean that there are no archaeological sites.",
  analysisId: (id: string) => `${result.analysisIdRow} ${id}`,
  analyzedOn: (dates: string) => `Analyzed on ${dates}`,
  caption: (names: string) => `Comparison of analyzed zones: ${names}`,

  groups: {
    zone: result.zoneHeading,
    risk: result.riskHeading,
    confidence: result.confidenceHeading,
    uncertainty: result.uncertaintyHeading,
    heritage: result.heritageHeading,
    impact: "Development impact",
    checks: result.checksHeading,
    opinion: result.recommendationTitle,
  },

  riskHint: "Scores are relative ranks within Gyeongju (0–100).",

  rows: {
    area: result.areaRow,
    analyzedShare: "Share analyzed",
    developmentType: conditions.type,
    buildingArea: "Building footprint",
    infrastructureArea: "Road and infrastructure area",
    floorsAbove: conditions.floorsAbove,
    floorsBelow: conditions.floorsBelow,
    depth: "Excavation depth",
    buffer: "Surrounding distance",
    warnings: "Warnings",
    classes: "Share of area by level",
    highShare: "Share rated ‘High’ or above",
    mean: result.mean,
    max: result.highest,
    lowest: result.lowestValue,
    highest: result.highestValue,
    typeRisk: (name: string) => `Risk: ${name}`,
    overlaps: result.overlapsHeading,
    nearby: "Nearby designated areas and protection zones (excluding overlaps)",
    nearest: "Distance to the nearest heritage site",
    excavation: result.excavationRow,
    highArea: result.highAreaRow,
    overlapRange: result.overlapRangeRow,
    opinion: "Opinion",
  },

  values: {
    notEntered: "Not entered",
    none: result.none,
    floors: (count: string) => `${count} ${plural(count, "floor", "floors")}`,
    meters: (value: string) => `${value} m`,
    meanMax: (mean: string, max: string) => `${result.mean} ${mean} · ${result.highest} ${max}`,
    count: (count: string) => `${count} ${plural(count, "area", "areas")}`,
    nearbyCount: (distance: string, count: string) => `${result.nearbyHeading(distance)}: ${count}`,
    withKind: (name: string, kind: string) => `${name} (${kind})`,
  },

  shareLabel: (name: string, metric: string) => `${name}, ${metric}: share of area by level`,
};
