/**
 * 인쇄용 사전 검토 보고서의 문구. 서버가 만든 문장(의견, 경고, 확인 사항, 한계, 출처 표기)은 여기에 두지 않고 그대로 보인다.
 * 구역 화면, 검증 안내와 같은 것은 같은 이름으로 보이도록 그쪽 문구를 가리킨다.
 */
import { evidenceKo } from "@/lib/cell-evidence/messages.ko";
import { zoneKo } from "@/lib/zone/messages.ko";

const zone = zoneKo.result;
const validation = evidenceKo.validation;

export const reportKo = {
  documentName: "문화유산 사전 검토 보고서(초안)",
  notLegal: "참고 자료, 법적 효력 없음",
  intro:
    "조사 우선순위를 검토하기 위한 참고 자료입니다. 법적 효력이 없으며, 최종 판단은 관계 기관과 전문가가 합니다.",
  previousAnalysis: "이 보고서는 이전 분석으로 만들었습니다.",
  currentAnalysisNote: "아래 내용은 지금 서버의 분석 기준이라 이 보고서의 분석과 다를 수 있습니다.",

  link: {
    label: "보고서 보기",
    saveFailed:
      "보고서 자료를 이 브라우저에 저장하지 못해 보고서를 열지 않았습니다. 브라우저의 저장 공간과 개인 정보 보호 설정을 확인해 주세요.",
  },

  screen: {
    loading: "보고서를 불러오는 중입니다.",
    missingHeading: "보고서 자료를 찾지 못했습니다.",
    missingBody:
      "지도에서 구역을 분석한 뒤 ‘보고서 보기’를 눌러 주세요. 보고서는 만든 브라우저에서만 열리고, 최근에 만든 5건만 남습니다.",
    brokenHeading: "보고서 자료를 읽지 못했습니다.",
    brokenBody: "지도에서 구역을 다시 분석한 뒤 ‘보고서 보기’를 눌러 주세요.",
    back: "지도로 돌아가기",
    print: "인쇄 또는 PDF로 저장",
    preparing: "자료를 불러오는 중이라 잠시 뒤에 인쇄할 수 있습니다.",
    metaFailed: "자료 이름과 검증 요약을 받지 못했습니다. 새로 고치면 다시 받습니다.",
    /** 다른 언어로 보는 보고서의 분석을 다시 받지 못해 서버 문장이 만들 때의 언어로 남을 때 */
    relocalizeFailed: "분석을 다시 불러오지 못해 일부 문장이 영어로 보입니다.",
    storageNote:
      "이 보고서는 만든 브라우저에서만 열립니다. 브라우저 저장소를 지우면 함께 사라지므로, 남기거나 전달하려면 PDF로 저장해 주세요.",
  },

  target: {
    heading: "대상 구역",
    name: "이름",
    center: "중심 좌표",
    centerValue: (lon: string, lat: string) => `경도 ${lon}, 위도 ${lat}`,
    area: zone.areaRow,
    perimeter: zone.perimeterRow,
    analyzedArea: zone.analyzedRow,
    analyzedPercent: "분석한 비율",
    water: zone.waterRow,
    outside: zone.outsideRow,
    none: zone.none,
  },

  map: {
    heading: "지도",
    preparing: "지도 그림을 만드는 중입니다.",
    unavailable: "지도 그림을 넣지 못했습니다.",
    reasons: {
      meta: "분석 정보를 받지 못해 지도를 그릴 수 없습니다.",
      layers: "위험도 타일이나 참고 레이어를 받지 못했습니다.",
      webgl: "브라우저에서 WebGL을 쓸 수 없습니다. 그래픽 가속 설정을 확인해 주세요.",
      timeout: "20초 안에 지도를 다 그리지 못했습니다.",
      load: "지도 구성요소를 불러오지 못했습니다.",
    },
    basemapMissing: "배경지도를 받지 못해 분석 결과만 그렸습니다.",
    /** 그림의 대체 글. 좌표는 넣지 않는다. 시 경계는 그림에 보일 때만 적는다. */
    alt: (boundary: boolean) =>
      `분석한 구역과 그 주변의 종합 위험도 5단계, 수면, 지정구역과 보호구역${boundary ? ", 경주시 경계" : ""}, 구역 선을 그린 지도입니다. 수치는 아래 표에 있습니다.`,
    legend: "지도 기호",
    zone: "분석 구역",
    heritagePoint: "지정·보호구역 위치",
    outside: "색 없음: 분석 범위(경주시) 밖",
    scale: "축척",
    scaleMeters: (meters: number) => `${meters}m`,
    scaleKilometers: (kilometers: number) => `${kilometers}km`,
    north: "위쪽이 북쪽입니다",
    attribution: "지도 출처",
  },

  warnings: {
    heading: "주의할 점",
    none: "따로 알린 주의할 점이 없습니다.",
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
    hint: "점수는 경주시 안의 순위(0–100)입니다.",
    bar: zone.riskBar,
    caption: zone.tableCaption,
    mean: zone.mean,
    highest: zone.highest,
    environment: (mean: string, max: string) => `${zone.environment} ${zone.mean} ${mean} · ${zone.highest} ${max}`,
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
    heading: "개발 조건과 영향",
    inputHeading: "입력한 개발 조건",
    impactHeading: "영향",
    type: zone.developmentRow,
    buildingArea: "건축면적",
    infrastructureArea: "도로·기반시설 면적",
    floorsAbove: "지상 층수",
    floorsBelow: "지하 층수",
    depth: "굴착 깊이",
    depthValue: (value: string) => `${value}m`,
    buffer: "주변 거리",
    notEntered: "입력하지 않음",
    floors: (count: string) => `${count}층`,
    floorsNote: "층수는 계산에 쓰지 않았습니다.",
    note: zone.impactNote,
    excavation: zone.excavationRow,
    assumed: zone.excavationAssumed,
    volume: zone.volumeRow,
    volumeValue: (value: string) => `${value}㎥`,
    highArea: zone.highAreaRow,
    overlapRange: zone.overlapRangeRow,
    noHighArea: zone.noHighArea,
    avoidable: zone.avoidable,
    unavoidable: zone.unavoidable,
  },

  checks: {
    heading: "확인할 사항과 근거 법령",
    checkedOn: zone.lawCheckedOn,
  },

  sources: {
    heading: "사용한 자료와 출처",
    unknown: zone.unknownSource,
    retrieved: zone.retrievedOn,
    noRetrieved: zone.retrievedUnknown,
    loading: "자료 이름과 출처 표기를 불러오는 중입니다.",
    unavailable: "자료 이름과 출처 표기를 받지 못했습니다.",
    ids: (ids: string) => `분석에 쓴 자료 번호: ${ids}`,
  },

  limits: {
    heading: "한계와 검증 요약",
    limitations: "한계",
    summary: "검증 요약",
    loading: "검증 결과를 불러오는 중입니다.",
    unavailable: "검증 결과를 받지 못했습니다.",
    notDone: validation.notDone,
    top: (area: string, value: string, interval: string, range: string) =>
      `점수 상위 ${area} 면적에 숨긴 유산이 들어온 비율은 ${value}(${interval}% 범위 ${range})입니다.`,
    topUnknown: (area: string) => `점수 상위 ${area} 면적에 숨긴 유산이 들어온 비율은 계산하지 못했습니다.`,
    random: validation.random,
    proximity: (value: string, interval: string, range: string) =>
      `근접도(알려진 유산과의 거리)만 쓰면 ${value}(${interval}% 범위 ${range})입니다.`,
    far: (distance: string, area: string, value: string, interval: string, range: string) =>
      `알려진 유산이 ${distance} 안에 없으면 상위 ${area} 면적에 들어온 비율은 ${value}(${interval}% 범위 ${range})입니다.`,
    farBelow: (distance: string, area: string, value: string, interval: string, range: string, random: string) =>
      `알려진 유산이 ${distance} 안에 없으면 상위 ${area} 면적에 들어온 비율은 ${value}(${interval}% 범위 ${range})로, 무작위(${random})보다 낮습니다.`,
    farUnknown: (distance: string) => `알려진 유산이 ${distance} 안에 없을 때의 비율은 계산하지 못했습니다.`,
  },

  info: {
    heading: "분석 정보",
    analysisId: zone.analysisIdRow,
    modelVersion: "모델 버전",
    dataStatus: "데이터 상태",
    analyzedAt: zone.analyzedAtRow,
    createdAt: "문서를 만든 시각",
  },

  note: {
    heading: "작성자 의견",
    label: "의견을 적어 주세요. 저장하지 않습니다.",
  },
} as const;
