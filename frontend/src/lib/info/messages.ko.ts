/** "정보" 패널의 다섯 묶음에서 새로 쓰는 문구. 옮겨 온 설명은 원래 자리(`messages.info` 등)에 그대로 둔다. */
import { withTopicParticle } from "@/lib/i18n/particles";

export const infoKo = {
  groups: {
    guide: "안내",
    cautions: "유의사항",
    limits: "한계점",
    map: "지도 정보",
    sources: "자료 출처",
  },

  guide: {
    usageHeading: "쓰는 방법",
    usage: [
      "지도를 누르면 그 자리(100m 격자)의 위험도와 근거를 봅니다.",
      "지도 왼쪽 위에 도로명주소, 지번, 건물 이름을 적으면 그 자리로 갑니다.",
      "‘개발 구역’에서 구역을 그리거나 주소로 만들고, 조건을 넣어 분석합니다.",
      "분석한 구역은 보고서로 인쇄하거나 PDF로 저장합니다.",
      "‘레이어’에서 지표, 참고 자료, 과거 지도를 켜고 끕니다.",
    ],
    /** 용어 설명. 영어 화면은 영어 용어 뒤에 여기의 한국어 용어를 붙인다(두 목록의 순서가 같아야 한다). */
    termsHeading: "용어",
    terms: [
      {
        term: "지정구역",
        meaning: "국가나 시·도가 지정한 유산이 있는 구역입니다.",
      },
      {
        term: "보호구역",
        meaning: "지정한 유산을 보호하려고 그 둘레에 따로 정한 구역입니다.",
      },
      {
        term: "국보·보물·사적",
        meaning: "국가가 지정한 종목입니다. 시·도가 지정한 유산과 국가나 시·도가 등록한 근현대 유산도 있습니다.",
      },
      {
        term: "역사문화환경 보존지역",
        meaning: "지정·보호구역 둘레에서 시·도 조례로 범위를 정하는 지역입니다. 이곳의 건설공사는 영향진단 대상이 될 수 있습니다.",
      },
      {
        term: "영향진단",
        meaning: "건설공사가 국가유산에 미칠 영향을 미리 살피는 제도입니다. 2025년 2월 14일에 시행된 국가유산영향진단법에 따릅니다.",
      },
      {
        term: "매장유산 유존지역",
        meaning: "땅속에 유산이 있는 것으로 알려진 지역입니다. CHIGIS에는 이 자료가 없습니다.",
      },
      {
        term: "지표조사·발굴조사",
        meaning: "지표조사는 땅을 파지 않고 유산의 흔적을 찾고, 발굴조사는 땅을 파서 확인합니다. CHIGIS에는 어디를 조사했는지 보여 주는 자료가 없습니다.",
      },
    ],
    moreHeading: "더 살펴보기",
  },

  cautions: {
    consult: "개발 계획을 정하기 전에 관할 기관과 협의하세요. 여기 나오는 확인할 사항은 관련 법령을 안내하는 참고 자료입니다.",
    zoneStorage: "그린 구역은 지울 때까지 이 브라우저에만 남습니다. 분석할 때 모양과 조건을 서버로 보내지만 서버는 저장하지 않습니다. 가져온 GeoJSON 파일은 이 브라우저에서만 읽습니다.",
    addressPrivacy: "적은 주소는 저장하지 않으며 이 서비스의 서버 안에서만 찾습니다. 고른 주소를 구역 이름으로 쓰면 그 이름은 구역과 함께 이 브라우저에 남습니다.",
    basemapTiles:
      "일반 배경지도를 켜면 보고 있는 지역의 지도 조각을 OpenFreeMap에서 받습니다. ‘배경 없음’을 고르면 받지 않습니다.",
    /** 배경지도 스타일 주소를 바꿔 쓰면 제공처를 단정하지 않는다. */
    customBasemapTiles:
      "일반 배경지도를 켜면 보고 있는 지역의 지도 조각을 배경지도 제공처에서 받습니다. ‘배경 없음’을 고르면 받지 않습니다.",
  },

  limits: {
    /** 분석 정보를 받기 전. 비어 있는 묶음이 "한계가 없다"로 읽히지 않게 한다. */
    waitingForMeta: "분석 정보를 받으면 분석 결과의 한계도 함께 보여 드립니다.",
    missingHeading: "넣지 못한 자료",
    missing: (subject: string) =>
      `${withTopicParticle(subject)} 자료가 없어 넣지 못했습니다. 값을 지어내지 않고 비워 두었습니다.`,
    missingWhy: "넣지 못한 까닭 보기",
    historyHeading: "과거 지도",
    history: (median: string, max: string) => `지금 지도와 보통 ${median}, 최대 ${max} 어긋납니다.`,
  },

  map: {
    historyHeading: "과거 지도(옛 지형도)",
    terrainHeading: "표고와 경사",
    terrain:
      "표고와 경사는 Copernicus DEM GLO-30(약 30m)으로 계산했습니다. 나무와 건물의 높이가 들어 있어 실제 땅보다 높게 나오는 곳이 있습니다. 등고선으로 그리지는 않으며, 격자를 누르면 그 자리의 값을 봅니다.",
    analysisHeading: "분석 결과와 참고 자료",
    metricsTerm: "위험도·신뢰도·불확실성",
    computed: (cellSize: string, date: string, id: string) =>
      `${cellSize}m 격자로 계산한 값, 계산한 날 ${date}, 분석 ID ${id}`,
    zonesTerm: "지정·보호구역",
    baseTerm: "하천·경계",
    material: (title: string, collected: string) => `${title}, ${collected}`,
  },

  sources: {
    overlayHeading: "겹쳐 보는 자료",
    overlayName: "과거 지도(옛 지형도)",
    addressHeading: "주소 찾기에 쓴 자료",
    basisDate: (value: string) => `기준일 ${value}`,
    noBasisDate: "기준일 알 수 없음",
  },

  address: {
    heading: "주소로 찾은 자리",
    failed: "주소 자료의 정보를 불러오지 못했습니다.",
    retry: "다시 시도",
    retryName: "주소 자료 정보 다시 시도",
    placesCaption: (count: string) => `주소 ${count}건의 자리를 찾은 근거`,
    columns: { basis: "근거", count: "주소 수", percent: "비율" },
    basis: {
      official: "건물 출입구",
      building: (meters: string) => `건물 근처 ${meters}m`,
      estimate: (meters: string) => `어림 ${meters}m`,
      area: "범위만 앎",
    },
    testsCaption: "거리마다 확인한 시험 결과",
    testColumns: {
      distance: "거리",
      hidden: "숨기고 다시 찾은 시험에서 그 안에 든 비율",
      independent: "OpenStreetMap 번지와 견준 결과",
    },
    distance: (meters: string) => `${meters}m`,
    inside: (count: string, inside: string) => `${count}곳 가운데 ${inside}곳`,
    fewSamples: "수가 적어 판단하기 어려움",
    noValue: "값 없음",
  },
};
