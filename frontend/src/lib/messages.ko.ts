/**
 * 화면 공통 문구의 한국어. 영어는 같은 모양의 messages.en.ts에 두고(ADR-0014), 다른 파일은 messages.ts만 가져온다.
 * 용어 기준: docs/KNOWN_LIMITATIONS.md "결과 해석", docs/DECISIONS/0004-risk-index.md
 */
export const messagesKo = {
  app: {
    name: "CHIGIS",
    tagline: "경주시 문화유산 사전 검토",
    documentTitle: "CHIGIS · 경주시 문화유산 사전 검토",
    documentDescription:
      "경주시에서 개발 사업을 검토할 때 문화유산 조사 우선순위를 가늠하도록 돕는 지도 도구입니다.",
  },

  language: {
    /** 언어 스위치를 누른 뒤 화면 낭독기에 알리는 말. 고른 언어로 적는다. */
    announce: "언어: 한국어",
  },
  /** 다른 화면으로 가는 메뉴. 지도 화면의 도구 막대와 다른 화면의 머리글에 있다. */
  screens: {
    /** 단추에 보이는 글 */
    button: "다른 화면",
    /** 단추와 목록의 접근성 이름 */
    name: "다른 화면",
  },
  toolbar: {
    label: "도구 막대",
    layers: "레이어",
    fitAll: "전체 보기",
    info: "정보",
  },

  panel: {
    close: "닫기",
  },

  layers: {
    title: "레이어",
    basemapLegend: "배경지도",
    basemapStandard: "일반 지도",
    basemapStandardHint: "도로, 지명, 지형이 있는 지도",
    basemapNone: "배경 없음",
    basemapNoneHint: "단색 배경",
  },

  /** 왼쪽 패널의 분석 결과와 범례. 등급 이름과 경계는 분석 정보에서 온다. */
  analysis: {
    legend: "분석 결과",
    options: {
      risk: "종합 위험도",
      type: "유형별 위험도",
      environment: "환경 유사도만",
      confidence: "데이터 신뢰도",
      uncertainty: "예측 불확실성",
      none: "표시 안 함",
    },
    typeLabel: "유산 유형",
    descriptions: {
      risk: "경주시 안에서 비교한 조사 우선순위 점수입니다. 발견 확률이 아닙니다. 3km 안에 알려진 유산이 없는 곳은 근거가 부족해 낮게 나올 수 있습니다.",
      type: "고른 유형만 보고 경주시 안에서 비교한 점수입니다. 발견 확률이 아닙니다.",
      environment:
        "표고, 경사, 주변 저지대와의 높이 차, 하천까지의 거리가 지정유산이 있는 곳과 얼마나 닮았는지 본 순위입니다. 알려진 유산과의 거리를 쓰지 않아, 알려진 유산에서 먼 곳을 볼 때 함께 확인합니다.",
      confidence:
        "그 위치에 쓴 입력 자료가 얼마나 갖춰지고 충실한지 나타냅니다. 위험도가 맞는지를 나타내는 값이 아닙니다.",
      uncertainty:
        "계산 가정(요소의 비중, 거리 기준, 유산 표본)을 바꿨을 때 순위가 흔들리는 정도입니다. 빠진 자료나 위치 오차로 생기는 불확실성은 담지 않습니다.",
      none: "분석 결과를 지도에 칠하지 않습니다. 격자는 계속 고를 수 있습니다.",
    },
    environmentName: "환경 유사도",
    typeViewName: (type: string) => `${type} 위험도`,
    smallSample: "표본이 적어 거리만으로 계산했습니다.",
    scaleLabel: "색 표시 방식",
    scaleClasses: "5단계",
    scaleContinuous: "연속",
    opacity: "불투명도",
    opacityValue: (percent: number) => `${percent}%`,
    legendOf: (name: string) => `${name} 범례`,
    topShare: (percent: number) => `상위 ${percent}%`,
    notAnalyzed: "분석하지 않음(수면)",
    zoomHint: "지금 축척에서는 격자가 보이지 않습니다. 확대해 주세요.",
    loading: "분석 정보를 불러오는 중입니다.",
    loadFailed: "분석 정보를 불러오지 못했습니다.",
    retry: "다시 시도",
    retryName: "분석 정보 다시 시도",
    tileError: "지도 자료의 일부를 받지 못했습니다.",
    patternError:
      "지도의 점무늬와 빗금을 그리지 못했습니다. 색만으로는 예측 불확실성과 데이터 신뢰도를 구별하기 어렵습니다. 새로 고침해 주세요.",
    tileRetry: "다시 받기",
    dataStatus: {
      real: "실제 자료 산출",
      experimental: "실험적 산출",
      simulated: "시뮬레이션 데이터",
      unknown: "자료 상태 미확인",
    },
  },

  references: {
    heritageLegend: "문화유산",
    designated: "지정구역",
    protection: "보호구역",
    baseLegend: "지형·경계",
    waterways: "하천",
    boundary: "경주시 경계",
  },

  /** 선택한 격자의 요약 */
  cell: {
    title: "선택한 격자",
    clear: "선택 해제",
    /** 화면을 보지 않는 사람에게 선택 결과를 알리는 문장 */
    announce: (items: string[]) => `선택한 격자: ${items.join(", ")}`,
    typeHeading: "가장 높은 유형",
    nearestNone: "지정·보호구역 자료가 없습니다.",
    distance: (distance: string) => `거리 ${distance}`,
    environmentIn: (score: string, label: string) => `환경 유사도 ${score} ${label}`,
    loading: "격자 정보를 불러오는 중입니다.",
    loadFailed: "격자 정보를 불러오지 못했습니다.",
    retry: "다시 시도",
    id: "격자 ID",
    center: "중심 좌표",
    coordinates: (lat: string, lon: string) => `위도 ${lat} · 경도 ${lon}`,
    overlaps: "지정·보호구역과 겹칩니다",
    zones: { designated: "지정구역", protection: "보호구역" },
    nearest: "가장 가까운 유산",
    dominantType: "가장 높은 유형",
    meanings: {
      risk: "경주시 안에서 비교한 조사 우선순위 점수입니다. 발견 확률이 아닙니다.",
      confidence: "입력 자료가 얼마나 갖춰지고 충실한지 나타냅니다. 위험도가 맞는지를 나타내는 값이 아닙니다.",
      uncertainty:
        "계산 가정을 바꿀 때 점수가 흔들리는 폭입니다. 점수 차이가 이 폭보다 작은 두 곳은 가정에 따라 순서가 바뀔 수 있습니다.",
    },
    scoreOf: (name: string, score: string, label: string) => `${name} ${score} ${label}`,
    environmentOnly: (score: string, label: string) => `환경 유사도만 보면 ${score} ${label}`,
    gridNote: "격자 100m는 계산 단위이며 위치 정확도가 아닙니다.",
  },

  map: {
    label: "경주시 지도",
    description:
      "지도에 초점이 있을 때 방향키로 이동하고, 더하기·빼기 키나 마우스 휠로 확대·축소합니다. Enter를 누르면 화면 가운데의 격자를 고르고, Esc를 누르면 선택을 풉니다.",
    zoomIn: "확대",
    zoomOut: "축소",
    fitStudyArea: "경주시 전체 보기",
    attributionToggle: "출처 표시 전환",
    attributionFeedback: "지도 의견 보내기",
    logo: "MapLibre 로고",
    marker: "지도 표시",
    popupClose: "닫기",
    fullscreenEnter: "전체 화면으로 보기",
    fullscreenExit: "전체 화면 끝내기",
    geolocate: "내 위치 찾기",
    geolocateUnavailable: "내 위치를 사용할 수 없음",
    resetBearing: "지도를 북쪽 위로 맞추기",
    globeEnable: "지구본으로 보기",
    globeDisable: "평면 지도로 보기",
    terrainEnable: "지형 입체로 보기",
    terrainDisable: "지형 입체 끄기",
    gestureWindows: "Ctrl 키를 누른 채 휠을 돌리면 확대·축소됩니다",
    gestureMac: "⌘ 키를 누른 채 휠을 돌리면 확대·축소됩니다",
    gestureMobile: "두 손가락으로 지도를 움직이세요",
    unitMeters: "m",
    unitKilometers: "km",
    unitFeet: "ft",
    unitMiles: "mi",
    unitNauticalMiles: "해리",
    loading: "배경지도를 불러오는 중입니다",
    fatal:
      "지도를 표시하지 못했습니다. 브라우저의 그래픽 가속(WebGL) 설정을 확인한 뒤 새로 고침해 주세요.",
    loadFailed: "지도 구성요소를 불러오지 못했습니다. 서버 연결을 확인한 뒤 새로 고침해 주세요.",
    /** 분석 레이어의 출처 표기 */
    heritageAttribution: "국가유산청",
  },

  basemapNotice: {
    text: "배경지도 서버에 연결할 수 없어 기본 배경으로 표시합니다. 분석 기능은 그대로 사용할 수 있습니다.",
    retry: "다시 시도",
    retrying: "확인 중",
    retryFailed: "다시 시도했지만 아직 연결되지 않았습니다.",
  },

  /** 수, 날짜, 구간을 적는 모양(`lib/format.ts` 등). 받는 글자는 자릿점까지 찍은 수다. */
  format: {
    noData: "자료 없음",
    underOneSquareMeter: "1㎡ 미만",
    squareMeters: (value: string) => `${value}㎡`,
    squareKilometers: (value: string) => `${value}㎢`,
    meters: (value: string) => `${value}m`,
    kilometers: (value: string) => `${value}km`,
    date: (year: string, month: string, day: string) => `${year}. ${month}. ${day}.`,
    dateTime: (date: string, hour: string, minute: string) => `${date} ${hour}:${minute}`,
    below: (limit: number) => `${limit} 미만`,
    atLeast: (limit: number) => `${limit} 이상`,
  },

  status: {
    label: "상태 표시줄",
    pointerLabel: "커서",
    centerLabel: "중심",
    lng: "경도",
    lat: "위도",
    analysisId: (id: string, date: string) => `분석 ${id} · ${date}`,
    hover: (name: string, value: number, label: string) => `${name} ${value} ${label}`,
    scaleLabel: "축척",
    crs: "표시 EPSG:3857 · 분석 EPSG:5179",
    server: {
      checking: "서버 확인 중",
      unreachable: "서버 연결 안 됨",
      waiting: "서버가 켜지는 중일 수 있음(1분쯤)",
      noData: "분석 데이터 없음",
      ready: "분석 데이터 준비됨",
      recheck: "다시 확인",
    },
  },

  /** "정보" 패널의 "안내"·"유의사항"·"지도 정보"·"자료 출처"에 있는 설명. 묶음 이름과 새 문구는 `lib/info/messages.ko.ts` */
  info: {
    title: "정보",
    purpose: {
      heading: "CHIGIS가 하는 일",
      status: "실험 단계 · 공개 시연 · 연구용 시제품",
      body: [
        "경주시에서 개발 사업을 검토할 때, 땅속 문화유산을 먼저 살펴봐야 할 곳이 어디인지 가늠하도록 돕는 지도입니다.",
        "위치별 위험도와 그 근거를 조사 우선순위를 정하는 참고 자료로 보여 줍니다.",
      ],
    },
    limits: {
      items: [
        "유적이 있는 위치를 확정하지 않습니다.",
        "인허가, 보존, 법적 판단을 하지 않습니다. 위험도 점수는 법적 판정이나 발굴 허가를 대신하지 않으며, 최종 판단은 관계 기관과 전문가가 합니다.",
        "위험도는 경주시 안에서 비교한 상대 지수입니다. 발견 확률이나 정확도가 아닙니다.",
        "점수가 낮아도 유적이 없다는 뜻이 아닙니다. 아직 조사하지 않았거나 근거 자료가 부족한 곳일 수 있습니다. 3km 안에 알려진 유산이 없는 곳에는 ‘근거 부족’을 함께 적습니다.",
        "격자 100m는 계산 단위입니다. 위치가 100m 안에서 정확하다는 뜻이 아닙니다.",
      ],
    },
    metrics: {
      heading: "세 가지 지표",
      intro: "세 지표는 서로 다른 값이며 하나로 합치지 않습니다.",
      items: [
        {
          name: "위험도",
          meaning:
            "경주시 안에서 비교한 조사 우선순위 점수입니다. 유형마다 알려진 유산과의 가까움, 지형이 닮은 정도 등을 순위로 바꿔 평균하고, 네 유형의 점수를 유산 수에 따라 가중 평균한 뒤 다시 순위(0–100)로 바꿉니다. 발견 확률이 아닙니다.",
        },
        {
          name: "데이터 신뢰도",
          meaning:
            "그 위치에 쓴 입력 자료가 얼마나 갖춰지고 충실한지 나타냅니다. 위험도가 맞는지를 나타내는 값이 아닙니다. 위험도와 따로 계산하지만, 알려진 유산에서 멀수록 비교할 근거가 적어 낮아집니다.",
        },
        {
          name: "예측 불확실성",
          meaning:
            "계산 가정(요소의 비중, 거리 기준, 유산 표본)을 조금씩 바꿔 여러 번 계산했을 때 점수가 흔들리는 폭입니다. 가정에 대한 민감도일 뿐이며, 빠진 자료, 위치 오차, 계산 방식 자체의 선택에서 오는 불확실성은 담지 않습니다.",
        },
      ],
      /** 세 지표와 따로 적는 위험도의 한 요소. 네 번째 지표가 아니다. */
      part: {
        name: "환경 유사도(위험도의 한 요소)",
        meaning:
          "표고, 경사, 주변 저지대와의 높이 차, 하천까지의 거리가 지정유산이 있는 곳과 얼마나 닮았는지 본 순위입니다. 고분·묘, 불교유산, 생활·생산·기타 유형과 비교합니다. 성곽·관아는 유산이 적어 비교하지 않습니다.",
      },
    },
    analysisLimits: { heading: "분석 결과의 한계" },
    retrievedAt: (date: string) => `수집 ${date}`,
    noRetrieved: "수집 기록 없음",
    data: {
      lead: "지금 화면에서 쓰는 데이터는 배경지도 하나입니다.",
      leadWithAnalysis: "지금 화면에서는 배경지도와 분석 자료를 씁니다.",
      leadAnalysisOnly: "배경 없음을 골라 지금은 분석 자료만 씁니다. 일반 지도를 고르면 배경지도를 함께 씁니다.",
      basemapHeading: "배경지도",
      analysisHeading: "분석에 쓴 자료",
      noAttribution: "표기할 출처 문구가 없습니다.",
      leadNone: "배경 없음을 골라 지금은 쓰는 데이터가 없습니다. 일반 지도를 고르면 아래 지도를 씁니다.",
      rows: {
        name: "이름",
        provider: "제공",
        credit: "출처 표기",
        purpose: "용도",
        crs: "좌표계",
        status: "데이터 상태",
        retrieved: "수집",
        terms: "이용 조건",
      },
      defaultBasemap: {
        name: "OpenFreeMap 일반 지도(Positron 스타일)",
        providerText: "OpenFreeMap",
        providerUrl: "https://openfreemap.org",
        creditPrefix: "OpenFreeMap",
        creditOpenMapTilesText: "© OpenMapTiles",
        creditOpenMapTilesUrl: "https://openmaptiles.org",
        creditMiddle: "Data from",
        creditOsmText: "OpenStreetMap",
        creditOsmUrl: "https://www.openstreetmap.org/copyright",
        terms:
          "무료이며 API 키가 필요 없습니다. 서버 사정으로 끊길 수 있어, 끊기면 단색 배경으로 바꿉니다.",
      },
      customBasemap: {
        name: "설정에서 지정한 배경지도 스타일",
        provider: "스타일 주소를 지정한 쪽",
        credit: "지도 오른쪽 아래에 표시됩니다.",
        terms: "이용 조건은 배경지도 제공처의 안내를 따릅니다.",
      },
      purposeText: "위치를 가늠하는 화면 표시용입니다. 분석에는 쓰지 않습니다.",
      crsText: "화면 표시 EPSG:3857",
      statusText: "실제 지도 데이터(OpenStreetMap 기반)입니다. 가상 데이터가 아닙니다.",
      retrievedText: "지도를 볼 때마다 서버에서 받으며 저장하지 않습니다.",
    },
  },
} as const;
