/** 자료 품질 화면의 문구. 자료의 문장(주의 사항, 검사 설명, 이유)은 서버가 준 그대로 보인다. */
import type { QualityStatus, DataStatus, Dataset } from "@/lib/api";

const status: Readonly<Record<DataStatus, string>> = {
  real: "실제 자료",
  experimental: "실험 자료",
  simulated: "시뮬레이션 데이터",
  unknown: "자료 상태 미확인",
};

const license: Readonly<Record<Dataset["license_status"], string>> = {
  confirmed: "확인함",
  unconfirmed: "확인하지 못함",
};

const checkStatus: Readonly<Record<QualityStatus, string>> = { fail: "실패", warn: "확인 필요", pass: "통과" };

export const qualityKo = {
  title: "자료 품질과 이용 조건",
  documentTitle: "자료 품질과 이용 조건 · CHIGIS",
  back: "지도로 돌아가기",
  guide: [
    "분석에 쓰는 자료의 출처, 검사 결과, 빈 값을 보여 줍니다.",
    "검사 결과는 자료를 읽을 때 조심할 곳을 알려 주는 것이며, 합친 품질 점수는 만들지 않습니다.",
  ],
  /** 정보 패널에서 이 화면을 여는 링크 */
  infoLink: "자료 품질과 이용 조건 자세히 보기",
  unknown: "알려지지 않음",
  notFetched: "아직 받지 않음",
  noAttribution: "표기할 출처 문구가 없습니다.",
  loading: "불러오는 중입니다.",
  retry: "다시 시도",
  unexpected: "자료를 불러오지 못했습니다.",
  datasets: {
    failed: "자료 목록을 불러오지 못했습니다.",
    retryName: "자료 목록 다시 시도",
    empty: "등록된 자료가 없습니다.",
  },
  meta: { failed: "분석 정보를 불러오지 못했습니다.", retryName: "분석 정보 다시 시도" },
  table: {
    heading: "한눈에 보는 표",
    caption: "자료마다 제공 기관, 받은 날짜, 기준 시점, 수량, 이용 조건, 검사 결과",
    dataset: "자료",
    columns: {
      org: "제공 기관",
      retrieved: "받은 날짜",
      validTime: "기준 시점",
      count: "수량",
      license: "이용 조건",
      checks: "검사",
    },
  },
  license,
  /** 수량과 서버가 준 단위(건, 화소, 장) */
  recordCount: (count: string, unit: string) => `${count}${unit}`,
  counts: (warn: number, fail: number, pass: number) => `확인 필요 ${warn} · 실패 ${fail} · 통과 ${pass}`,
  groups: {
    used: "분석에 쓴 자료",
    unused: "분석에 쓰지 않은 자료",
    unusedNote: "위험도 계산에는 쓰지 않았습니다.",
  },
  details: {
    heading: "자료마다 자세히",
    toggle: "자세한 내용",
    rows: {
      use: "쓰임",
      exclusion: "쓰지 않은 까닭",
      extent: "덮는 범위",
      crs: "좌표계",
      processingCrs: "처리할 때의 좌표계",
      processing: "처리 과정",
      geometry: "기하 유형",
      resolution: "해상도",
      positionError: "위치 오차",
      status: "자료 상태",
      license: "이용 조건 원문",
      attribution: "출처 표기",
      notes: "주의 사항",
      source: "출처 링크",
    },
    /** 좌표를 쓰지 않아 처리할 때의 좌표계가 없는 자료 */
    noCoordinates: "좌표를 쓰지 않음",
    status,
  },
  checks: {
    heading: "검사 결과",
    status: checkStatus,
    expected: (value: string) => `기대값: ${value}`,
    passed: (count: number) => `통과한 검사 ${count}건`,
    showRest: (count: number) => `나머지 ${count}개 보기`,
    hideRest: "처음 10개만 보기",
    partial: (omitted: number) => `일부만 보입니다. 이 밖에 ${omitted}건이 더 있습니다.`,
  },
  missing: {
    heading: "분석에 넣지 못한 입력",
    lead: "없는 자료는 추정해서 채우지 않았습니다. 자료가 없어 데이터 신뢰도에서 감점한 항목은 지도에서 격자를 누르면 볼 수 있습니다.",
    none: "분석에 넣지 못한 입력이 없습니다.",
  },
} as const;
