/**
 * 개발 구역 화면의 문구. 서버가 만든 문장(의견, 확인 사항, 경고, 한계)은 여기에 두지 않고 그대로 보인다.
 * 판단으로 읽히는 말(허가, 적합, 안전)과 점수를 확률·정확도로 부르는 말은 쓰지 않는다.
 */
import type { CheckStatus, DataStatus, DevelopmentType, ZoneKind } from "@/lib/api";
import { messagesKo } from "@/lib/messages.ko";

export const zoneKo = {
  panel: {
    /** 패널 제목이자 도구 막대 버튼 */
    title: "개발 구역",
    busy: "지도에서 그리거나 고치는 중입니다. 끝내거나 취소한 뒤에 쓸 수 있습니다.",
  },

  list: {
    heading: "만든 구역",
    storageNote: "이 브라우저에만 저장되며 서버에는 저장되지 않습니다.",
    empty: "아직 만든 구역이 없습니다. 좌표를 넣거나 파일에서 가져와 만들어 주세요.",
    emptyWithDrawing: "아직 만든 구역이 없습니다. 지도에 그리거나, 좌표를 넣거나, 파일에서 가져와 만들어 주세요.",
    count: (count: number, max: number) => `구역 ${count}/${max}개`,
    full: (max: number) => `구역은 ${max}개까지 만들 수 있습니다. 하나를 지운 뒤 만들어 주세요.`,
    defaultName: (number: number) => `구역 ${number}`,
    rename: "이름 바꾸기",
    renameLabel: "구역 이름",
    save: "저장",
    cancel: "취소",
    nameRule: "이름은 1–50자로 넣어 주세요.",
    show: "지도에서 보기",
    remove: "삭제",
    confirmRemove: "이 구역을 삭제할까요? 되돌릴 수 없습니다.",
    confirmYes: "삭제하기",
    lost: "저장해 둔 내용 가운데 읽지 못한 것은 버렸습니다.",
    saveFailed: "이 브라우저에 저장하지 못했습니다. 새로 고치면 구역이 사라질 수 있습니다.",
  },

  shape: {
    heading: "선택한 구역",
    screenValue: "화면 계산값",
    analysisValue: "분석 결과",
    area: "면적",
    perimeter: "둘레",
    edit: "모양 고치기",
    holes: "구멍이 있는 구역은 지도에서 모양을 고칠 수 없습니다.",
  },

  importing: {
    title: "파일에서 가져오기",
    hint: "QGIS 등에서 GeoJSON 형식, 경위도(EPSG:4326)로 내보낸 파일의 면을 구역으로 가져옵니다. 파일은 이 브라우저에서만 읽습니다. 분석 결과는 가져오지 않으므로 추가한 뒤 분석해 주세요.",
    choose: "파일 고르기",
    reading: "파일을 읽는 중입니다.",
    found: (total: number) => `파일에서 면 ${total}개를 찾았습니다.`,
    truncated: (shown: number) => `처음 ${shown}개만 보입니다.`,
    skippedPoints: (count: number) => `점 ${count}개`,
    skippedLines: (count: number) => `선 ${count}개`,
    skippedOthers: (count: number) => `그 밖의 항목 ${count}개`,
    skipped: (list: string) => `면이 아니어서 건너뛴 것: ${list}`,
    room: (room: number, selected: number) => `남은 자리 ${room}개 · 고른 것 ${selected}개`,
    noRoom: "남은 자리가 없습니다. 구역을 하나 지운 뒤 추가해 주세요.",
    noneUsable: "추가할 수 있는 면이 없습니다.",
    listLabel: "가져올 면",
    unnamed: (order: number) => `이름 없음(파일의 ${order}번째 면, 추가할 때 자동 이름)`,
    approxArea: (area: string) => `어림한 면적 ${area}`,
    usable: "추가할 수 있습니다.",
    unusable: (reason: string) => `추가할 수 없습니다. ${reason}`,
    conditionsKept: "개발 조건도 가져옵니다.",
    conditionsDropped: "개발 조건이 올바르지 않아 모양과 이름만 가져옵니다.",
    add: "선택한 구역 추가",
    cancel: "취소",
    added: (count: number) => `구역 ${count}개를 추가했습니다.`,
    /** 면마다 쓸 수 없는 이유 */
    problems: {
      badPoints: "점이 모자라거나 숫자가 아닙니다.",
      notClosed: "고리가 닫혀 있지 않습니다(첫 점과 끝 점이 다릅니다).",
      tooManyVertices: "꼭짓점이 2,000개를 넘습니다(구멍 포함).",
      crossing: "고리의 선이 스스로 만납니다.",
      outside: "경주시 밖에 있습니다.",
      tooSmall: "면적이 100㎡보다 작습니다.",
      tooLarge: "면적이 100㎢보다 큽니다.",
    },
    /** 파일 전체를 읽지 않는 이유 */
    errors: {
      wrongType: "GeoJSON 파일(.geojson, .json)만 읽습니다. QGIS에서 GeoJSON 형식으로 내보내 주세요.",
      tooBig: "파일이 5MB를 넘어 읽지 않았습니다.",
      unreadable: "파일을 읽지 못했습니다. 다시 골라 주세요.",
      empty: "빈 파일입니다.",
      encoding: "UTF-8이 아닌 글자가 있어 읽지 않았습니다. QGIS에서 인코딩을 UTF-8로 골라 다시 내보내 주세요.",
      notReadable: "파일의 내용을 읽을 수 없습니다. 파일이 손상되었거나 GeoJSON 형식이 아닐 수 있습니다.",
      notGeoJson: "GeoJSON 형식의 파일이 아닙니다. QGIS에서 GeoJSON 형식, EPSG:4326으로 다시 내보내 주세요.",
      crs: (name: string) => `좌표계가 ${name}인 파일은 읽지 않습니다. QGIS에서 EPSG:4326으로 내보내 주세요.`,
      unknownCrs: "좌표계를 알 수 없는 파일은 읽지 않습니다. QGIS에서 EPSG:4326으로 내보내 주세요.",
      notLonLat: "경위도가 아닌 좌표로 보입니다. QGIS에서 EPSG:4326으로 내보내 주세요.",
      swapped: "경도와 위도가 뒤바뀐 것으로 보입니다. 첫 값이 경도, 둘째 값이 위도가 되게 고친 파일을 골라 주세요.",
      noPolygon: "파일에 읽을 수 있는 면이 없습니다.",
      noGeometry: "파일에 도형이 없습니다.",
    },
  },

  exporting: {
    one: "이 구역 내보내기",
    all: "모든 구역 내보내기",
    noResult: "분석 결과 없이 모양과 조건만 내보냅니다.",
    someWithoutResult: (count: number) => `분석 결과가 없는 구역 ${count}개는 모양과 조건만 내보냅니다.`,
    done: (count: number) => `구역 ${count}개를 GeoJSON 파일로 내보냈습니다.`,
    blanked: "입력이 올바르지 않은 조건은 비워 두었습니다.",
    failed: "파일을 만들지 못했습니다. 다시 시도해 주세요.",
  },

  drawing: {
    heading: "새 구역",
    polygon: "다각형 그리기",
    circle: "원형 그리기",
    freehand: "자유형 그리기",
    /** 지도 위쪽 띠의 이름 */
    bar: "그리기 안내",
    hints: {
      polygon:
        "지도를 눌러 꼭짓점을 찍으세요. 3개 이상 찍은 뒤 첫 점이나 마지막 점을 다시 누르거나 ‘그리기 완료’를 누르면 끝납니다.",
      circle: "원의 가운데에서 바깥쪽으로 끌어 그리세요. 손을 떼면 끝납니다.",
      freehand: "누른 채로 구역의 테두리를 따라 끌어 그리세요. 손을 떼면 끝납니다.",
      edit: "꼭짓점을 끌어 옮기고, 변 가운데의 작은 점을 눌러 더합니다. 구역 안쪽을 끌면 통째로 옮겨집니다. 꼭짓점은 오른쪽 버튼으로 지우거나 ‘꼭짓점 지우기’를 켜고 누릅니다.",
      delete: "지울 꼭짓점을 누르세요. 꼭짓점은 3개 이상 남아야 합니다.",
    },
    finish: "그리기 완료",
    save: "편집 완료",
    cancel: "취소",
    deleteVertex: "꼭짓점 지우기",
    dismiss: "닫기",
    notices: {
      created: (name: string) => `새 구역을 만들었습니다: ${name}. 개발 조건을 넣고 분석해 주세요.`,
      saved: "고친 모양을 저장했습니다.",
      unchanged: "모양은 바뀌지 않았습니다.",
      drawCancelled: "그리기를 취소했습니다.",
      editCancelled: "편집을 취소했습니다. 모양은 바뀌지 않았습니다.",
      basemapChanged: "배경지도가 바뀌어 그리던 모양이 지워졌습니다. 다시 그려 주세요.",
      screenChanged: "다른 화면에 다녀오면서 그리던 점이 지워졌습니다. 다시 그려 주세요.",
      unavailable: "지도에서 그리기를 시작하지 못했습니다. 새로 고침한 뒤 다시 시도해 주세요.",
      needThreePoints: "꼭짓점을 3개 이상 찍은 뒤에 눌러 주세요.",
      keepThree: "꼭짓점은 3개 이상 남아야 합니다.",
      deleteCrosses: "그 꼭짓점을 지우면 선이 서로 만나 지울 수 없습니다.",
    },
    /** 새로 그린 모양을 만들 수 없는 이유 */
    problems: {
      crossing: "선이 서로 만나거나 닿아 구역을 만들지 않았습니다. 겹치지 않게 다시 그려 주세요.",
      tooSmall: "구역이 너무 작습니다. 100㎡ 이상으로 다시 그려 주세요.",
      tooLarge: "구역이 너무 넓습니다(최대 100㎢). 지도를 확대한 뒤 다시 그려 주세요.",
      tooManyVertices: "꼭짓점이 너무 많습니다. 2,000개 이하로 다시 그려 주세요.",
    },
    /** 고친 모양을 저장할 수 없는 이유 */
    editProblems: {
      crossing: "선이 서로 만나거나 닿아 저장할 수 없습니다. 꼭짓점을 옮기거나 ‘취소’를 누르세요.",
      tooSmall: "구역이 100㎡보다 작아 저장할 수 없습니다.",
      tooLarge: "구역이 100㎢보다 넓어 저장할 수 없습니다.",
      tooManyVertices: "꼭짓점이 2,000개를 넘어 저장할 수 없습니다.",
    },
  },

  coordinates: {
    title: "주소나 좌표로 만들기",
    hint: "주소나 중심 좌표를 넣고 크기를 적어 사각형 구역을 만듭니다.",
    lon: "중심 경도",
    lat: "중심 위도",
    width: "가로(동서, m)",
    height: "세로(남북, m)",
    fill: "지도 중심 좌표로 채우기",
    noCenter: "지도의 중심을 알 수 없습니다. 잠시 뒤에 다시 눌러 주세요.",
    create: "사각형 만들기",
    lonRequired: "중심 경도를 넣어 주세요.",
    latRequired: "중심 위도를 넣어 주세요.",
    widthRequired: "가로 길이를 넣어 주세요.",
    heightRequired: "세로 길이를 넣어 주세요.",
    notNumber: "숫자로 넣어 주세요.",
    lonRange: (west: string, east: string) => `경주시 범위(${west}–${east}) 안의 경도를 넣어 주세요.`,
    latRange: (south: string, north: string) => `경주시 범위(${south}–${north}) 안의 위도를 넣어 주세요.`,
    sideRange: "1–20,000m 사이로 넣어 주세요.",
    areaRange: "가로 × 세로가 100㎡–100㎢가 되게 넣어 주세요.",
    created: "사각형 구역을 만들었습니다.",
  },

  conditions: {
    heading: "개발 조건",
    type: "개발 유형",
    typePlaceholder: "골라 주세요",
    buildingArea: "건축면적(㎡)",
    infrastructureArea: "도로·기반시설 면적(㎡)",
    areaAssumption:
      "건축면적과 도로·기반시설 면적을 모두 비우면 구역에서 분석한 육지 전체를 굴착한다고 가정합니다. 하나라도 적으면 적은 값의 합을 씁니다. 0을 적으면 굴착이 없다는 뜻입니다.",
    floorsAbove: "지상 층수",
    floorsBelow: "지하 층수",
    floorsNote: "층수는 계산에 쓰지 않고 보고서에만 적습니다.",
    depth: "굴착 깊이(m)",
    depthNote: "비우면 굴착 부피를 계산하지 않습니다.",
    buffer: "주변 거리(m)",
    bufferNote: "100–1,000m. 비우면 500m로 봅니다.",
    typeRequired: "개발 유형을 골라 주세요.",
    notNumber: "숫자로 넣어 주세요. 예: 12,000",
    areaRange: "0–100,000,000㎡ 사이로 넣어 주세요.",
    floorsRange: "0–200 사이의 정수로 넣어 주세요.",
    depthRange: "0–1,000m 사이로 넣어 주세요.",
    bufferRange: "100–1,000m 사이의 정수로 넣어 주세요.",
    analyze: "분석하기",
    analyzing: "분석 중",
    analyzingNote: "분석 중입니다. 다시 누르면 새로 요청합니다.",
  },

  failure: {
    retry: "다시 시도",
    unknown: "분석 결과를 처리하지 못했습니다. 다시 시도해 주세요.",
  },

  result: {
    region: "분석 결과",
    ready: "분석 결과가 나왔습니다.",
    stale: "구역이나 조건이 바뀌었습니다. 다시 분석하세요.",
    previousTag: "이전 결과",
    recommendationTitle: "조사 우선순위 의견",
    partialTitle: "분석한 부분의 결과",
    underTenthPercent: "0.1% 미만",
    analyzedSentence: (percent: string) =>
      `그린 구역 가운데 ${percent}${percent.endsWith("미만") ? "을" : "를"} 분석했습니다.`,
    notLegal: "참고 의견이며 법적 판단이 아닙니다.",

    zoneHeading: "구역",
    areaRow: "면적",
    perimeterRow: "둘레",
    analyzedRow: "분석한 면적",
    waterRow: "수면(분석 안 함)",
    outsideRow: "경주시 밖",
    none: "없음",

    riskHeading: "위험도",
    riskBar: "구역 안 위험도 등급별 면적",
    tableCaption: "위험도 등급별 면적(구역 안)",
    levelColumn: "등급",
    areaColumn: "면적",
    percentColumn: "비율",
    mean: "평균",
    highest: "최고",
    lowestValue: "가장 낮은 값",
    highestValue: "가장 높은 값",
    openMaxCell: "최고 점수 격자 보기",
    environment: "환경 유사도(지형 조건만)",

    confidenceHeading: "데이터 신뢰도",
    confidenceHint: "높을수록 근거 자료가 충실합니다.",
    confidenceBar: "구역 안 신뢰도 등급별 면적",
    uncertaintyHeading: "예측 불확실성",
    uncertaintyHint: "높을수록 점수가 흔들리기 쉽습니다.",
    uncertaintyBar: "구역 안 불확실성 등급별 면적",

    surroundingsHeading: (distance: string) => `주변 ${distance}와 비교`,
    inside: "구역 안",
    around: (distance: string) => `주변 ${distance}`,
    aroundArea: "주변에서 분석한 면적",
    noSurroundingLand: "둘레에 분석할 육지가 없습니다.",
    itemColumn: "항목",
    riskMean: "위험도 평균",
    riskMax: "위험도 최고",
    environmentMean: "환경 유사도 평균",
    confidenceMean: "신뢰도 평균",
    confidenceMin: "신뢰도 가장 낮은 값",
    uncertaintyMean: "불확실성 평균",
    uncertaintyMax: "불확실성 가장 높은 값",
    riskPairBar: (where: string) => `${where} 위험도`,
    confidencePairBar: (where: string) => `${where} 신뢰도`,
    uncertaintyPairBar: (where: string) => `${where} 불확실성`,

    typesHeading: "유형별 결과",
    typesCaption: "유형별 위험도(구역 안)",
    typeColumn: "유형",

    heritageHeading: "지정유산",
    overlapsHeading: "겹치는 지정·보호구역",
    noOverlaps: "겹치는 지정·보호구역이 없습니다.",
    overlapArea: "겹친 면적",
    nearbyHeading: (distance: string) => `주변 ${distance} 안`,
    noNearby: (distance: string) => `주변 ${distance} 안에 더 있는 지정·보호구역이 없습니다.`,
    nearestHeading: "가장 가까운 것",
    noNearestData: "지정·보호구역 자료가 없어 알 수 없습니다.",
    touching: "구역과 겹칩니다",
    noEra: "시대 자료 없음",
    heritageNote:
      "거리는 구역에서 지정구역과 보호구역을 합친 모양까지 잰 값입니다. 지정되지 않은 유적은 이 목록에 없습니다.",

    impactHeading: "개발 조건에 따른 영향",
    impactNote: "입력한 조건과 도형의 면적만 비교한 가정 기반 계산입니다.",
    developmentRow: "개발 유형",
    excavationRow: "굴착 예상 면적",
    excavationAssumed: "분석한 육지 전체를 굴착한다고 가정",
    volumeRow: "굴착 예상 부피",
    volumeValue: (value: string) => `${value}㎥`,
    highAreaRow: "‘높음’ 이상 구간",
    overlapRangeRow: "겹쳐 굴착될 수 있는 범위",
    noHighArea: "‘높음’ 이상 구간이 없습니다.",
    avoidable: "배치를 조정하면 ‘높음’ 이상 구간을 피할 수 있습니다(면적만 비교).",
    unavoidable: "‘높음’ 이상 구간을 모두 피하기는 어렵습니다(면적만 비교).",

    checksHeading: "확인할 사항",
    lawCheckedOn: (date: string) => `법령 확인일 ${date}`,

    limitsHeading: "한계와 출처",
    sourcesHeading: "사용한 자료",
    sourcesUnavailable: "자료 이름과 출처 표기를 불러오지 못했습니다. ‘정보’ 패널의 ‘자료 출처’에서 확인할 수 있습니다.",
    unknownSource: "이름을 알 수 없는 자료",
    retrievedOn: (date: string) => `수집 ${date}`,
    retrievedUnknown: "수집 기록 없음",
    dataStatusRow: "분석 자료 상태",
    analysisIdRow: "분석 ID",
    analyzedAtRow: "분석 시각",
  },
} as const;

/** 개발 유형의 이름. 보고서도 같은 이름을 쓴다. */
/**
 * 내보낸 GeoJSON 파일 안에 넣는 문구. 화면 문구(`zoneKo`)는 "확률"이라는 말을 아예 쓰지 않으므로,
 * 그 말을 부정하는 이 안내는 따로 둔다.
 */
export const exportFileKo = {
  notice: "참고 자료이며 법적 효력이 없습니다. 점수는 유산이 발견될 확률이 아닙니다.",
};

export const developmentTypeKo: Readonly<Record<DevelopmentType, string>> = {
  housing: "주택",
  commercial: "상업시설",
  industrial: "산업시설",
  road: "도로",
  public: "공공시설",
  energy: "에너지 시설",
  other: "기타",
};

export const checkStatusKo: Readonly<Record<CheckStatus, string>> = {
  may_apply: "해당할 수 있음",
  not_indicated: "지금 자료로는 해당하지 않음",
  unknown: "확인 필요",
};

export const zoneKindKo: Readonly<Record<ZoneKind, string>> = {
  designated: "지정구역",
  protection: "보호구역",
};

/** 지도 화면과 같은 이름을 쓴다. 보고서도 여기서 가져간다. */
export const dataStatusKo: Readonly<Record<DataStatus, string>> = messagesKo.analysis.dataStatus;
