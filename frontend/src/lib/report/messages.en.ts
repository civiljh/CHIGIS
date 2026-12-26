/**
 * 인쇄용 사전 검토 보고서의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다.
 * 구역 화면과 같은 이름은 `zoneEn`의 것을 가리킨다. 검증 안내의 두 문장은 A의 사전과 같아야 한다(지시서가 정한 말).
 */
import type { Shape } from "@/lib/i18n/localized";
import { zoneEn } from "@/lib/zone/messages.en";
import { plural } from "@/lib/zone/plural";
import type { reportKo } from "./messages.ko";

const zone = zoneEn.result;

export const reportEn: Shape<typeof reportKo> = {
  documentName: "Cultural heritage preliminary review report (draft)",
  notLegal: "Reference material, no legal effect",
  intro:
    "Reference material for reviewing survey priorities. It has no legal effect, and the final judgment is made by the relevant authorities and experts.",
  previousAnalysis: "This report was made from an earlier analysis.",
  currentAnalysisNote:
    "The contents below follow the analysis the server uses now, so they may differ from the analysis of this report.",

  link: {
    label: "View report",
    saveFailed:
      "The report was not opened, because the report data could not be saved in this browser. Check the browser's storage space and privacy settings.",
  },

  screen: {
    loading: "Loading the report.",
    missingHeading: "The report data was not found.",
    missingBody:
      "Analyze a zone on the map, then press ‘View report’. A report opens only in the browser where it was made, and only the 5 most recent ones are kept.",
    brokenHeading: "Could not read the report data.",
    brokenBody: "Analyze the zone on the map again, then press ‘View report’.",
    back: "Back to map",
    print: "Print or save as PDF",
    preparing: "Loading data. You can print in a moment.",
    metaFailed: "Could not get the data names and validation summary. Reload to get them again.",
    relocalizeFailed: "Some sentences are shown in Korean because the analysis could not be loaded again.",
    storageNote:
      "This report opens only in the browser where it was made. It is lost if the browser storage is cleared, so save it as a PDF to keep or share it.",
  },

  target: {
    heading: "Target zone",
    name: "Name",
    center: "Center coordinates",
    centerValue: (lon: string, lat: string) => `Longitude ${lon}, latitude ${lat}`,
    area: zone.areaRow,
    perimeter: zone.perimeterRow,
    analyzedArea: zone.analyzedRow,
    analyzedPercent: "Share analyzed",
    water: zone.waterRow,
    outside: zone.outsideRow,
    none: zone.none,
  },

  map: {
    heading: "Map",
    preparing: "Making the map picture.",
    unavailable: "Could not include the map picture.",
    reasons: {
      meta: "The map cannot be drawn, because the analysis information was not received.",
      layers: "The risk tiles or reference layers were not received.",
      webgl: "WebGL is not available in this browser. Check the graphics acceleration settings.",
      timeout: "The map could not be drawn completely within 20 seconds.",
      load: "Could not load the map components.",
    },
    basemapMissing: "The basemap was not received, so only the analysis results are drawn.",
    alt: (boundary: boolean) =>
      `Map showing the analyzed zone and its surroundings with the 5 levels of overall risk, water, designated areas and protection zones${boundary ? ", the Gyeongju boundary" : ""} and the zone outline. The figures are in the tables below.`,
    legend: "Map key",
    zone: "Analyzed zone",
    heritagePoint: "Location of a designated area or protection zone",
    outside: "No color: outside the analysis extent (Gyeongju)",
    scale: "Scale",
    scaleMeters: (meters: number) => `${meters} m`,
    scaleKilometers: (kilometers: number) => `${kilometers} km`,
    north: "North is up",
    attribution: "Map attribution",
  },

  warnings: {
    heading: "Points to note",
    none: "No other points to note were reported.",
  },

  recommendation: {
    title: zone.recommendationTitle,
    note: zone.notLegal,
  },

  levels: {
    level: zone.levelColumn,
    area: zone.areaColumn,
    percent: zone.percentColumn,
  },

  risk: {
    heading: zone.riskHeading,
    hint: "Scores are relative ranks within Gyeongju (0–100).",
    bar: zone.riskBar,
    caption: zone.tableCaption,
    mean: zone.mean,
    highest: zone.highest,
    environment: (mean: string, max: string) => `${zone.environment}: mean ${mean} · highest ${max}`,
  },

  confidence: {
    heading: zone.confidenceHeading,
    hint: zone.confidenceHint,
    bar: zone.confidenceBar,
    lowest: zone.lowestValue,
  },

  uncertainty: {
    heading: zone.uncertaintyHeading,
    hint: zone.uncertaintyHint,
    bar: zone.uncertaintyBar,
    highest: zone.highestValue,
  },

  surroundings: {
    heading: zone.surroundingsHeading,
    inside: zone.inside,
    around: zone.around,
    area: zone.aroundArea,
    none: zone.noSurroundingLand,
    item: zone.itemColumn,
    riskMean: zone.riskMean,
    riskMax: zone.riskMax,
    environmentMean: zone.environmentMean,
    confidenceMean: zone.confidenceMean,
    confidenceMin: zone.confidenceMin,
    uncertaintyMean: zone.uncertaintyMean,
    uncertaintyMax: zone.uncertaintyMax,
    riskBar: zone.riskPairBar,
    confidenceBar: zone.confidencePairBar,
    uncertaintyBar: zone.uncertaintyPairBar,
  },

  types: {
    heading: zone.typesHeading,
    caption: zone.typesCaption,
    column: zone.typeColumn,
    mean: zone.mean,
    highest: zone.highest,
  },

  heritage: {
    heading: zone.heritageHeading,
    overlaps: zone.overlapsHeading,
    noOverlaps: zone.noOverlaps,
    overlapArea: zone.overlapArea,
    nearby: zone.nearbyHeading,
    noNearby: zone.noNearby,
    nearest: zone.nearestHeading,
    noNearest: zone.noNearestData,
    touching: zone.touching,
    noEra: zone.noEra,
    note: zone.heritageNote,
  },

  conditions: {
    heading: "Development conditions and impact",
    inputHeading: "Entered development conditions",
    impactHeading: "Impact",
    type: zone.developmentRow,
    buildingArea: "Building footprint",
    infrastructureArea: "Road and infrastructure area",
    floorsAbove: "Floors above ground",
    floorsBelow: "Floors below ground",
    depth: "Excavation depth",
    depthValue: (value: string) => `${value} m`,
    buffer: "Surrounding distance",
    notEntered: "Not entered",
    floors: (count: string) => `${count} ${plural(count, "floor", "floors")}`,
    floorsNote: "Floor counts were not used in the calculation.",
    note: zone.impactNote,
    excavation: zone.excavationRow,
    assumed: zone.excavationAssumed,
    volume: zone.volumeRow,
    volumeValue: (value: string) => `${value} m³`,
    highArea: zone.highAreaRow,
    overlapRange: zone.overlapRangeRow,
    noHighArea: zone.noHighArea,
    avoidable: zone.avoidable,
    unavoidable: zone.unavoidable,
  },

  checks: {
    heading: "Things to check and legal basis",
    checkedOn: zone.lawCheckedOn,
  },

  sources: {
    heading: "Data used and sources",
    unknown: zone.unknownSource,
    retrieved: zone.retrievedOn,
    noRetrieved: zone.retrievedUnknown,
    loading: "Loading the data names and attributions.",
    unavailable: "Could not get the data names and attributions.",
    ids: (ids: string) => `IDs of the data used in the analysis: ${ids}`,
  },

  limits: {
    heading: "Limitations and validation summary",
    limitations: "Limitations",
    summary: "Validation summary",
    loading: "Loading the validation results.",
    unavailable: "Could not get the validation results.",
    notDone: "This analysis was made without validation.",
    top: (area: string, value: string, interval: string, range: string) =>
      `The share of hidden heritage that fell in the top-scoring ${area} of the area is ${value} (${interval}% range ${range}).`,
    topUnknown: (area: string) =>
      `The share of hidden heritage that fell in the top-scoring ${area} of the area could not be calculated.`,
    random: (percent: string) => `Choosing at random would give ${percent}.`,
    proximity: (value: string, interval: string, range: string) =>
      `Using proximity only (distance to known heritage sites), it is ${value} (${interval}% range ${range}).`,
    far: (distance: string, area: string, value: string, interval: string, range: string) =>
      `When there is no known heritage within ${distance}, the share that fell in the top ${area} of the area is ${value} (${interval}% range ${range}).`,
    farBelow: (distance: string, area: string, value: string, interval: string, range: string, random: string) =>
      `When there is no known heritage within ${distance}, the share that fell in the top ${area} of the area is ${value} (${interval}% range ${range}), which is below random (${random}).`,
    farUnknown: (distance: string) => `The share when there is no known heritage within ${distance} could not be calculated.`,
  },

  info: {
    heading: "Analysis information",
    analysisId: zone.analysisIdRow,
    modelVersion: "Model version",
    dataStatus: "Data status",
    analyzedAt: zone.analyzedAtRow,
    createdAt: "Document created at",
  },

  note: {
    heading: "Author's comments",
    label: "Write your comments. They are not saved.",
  },
};
