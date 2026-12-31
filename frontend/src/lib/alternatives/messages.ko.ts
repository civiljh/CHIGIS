/**
 * 개발 대안 비교 화면의 문구. 구역 화면·구역 비교에 있는 이름은 그 사전의 것을 그대로 가리킨다.
 * 순위, 추천, 합친 점수, 어느 대안이 낫다고 읽히는 말을 두지 않는다. 점수를 확률이나 정확도로 부르지 않는다.
 * 의견·확인할 사항의 글은 서버의 글(`zone/texts.py`)과 글자 그대로 같다(시험이 시험용 응답과 견준다).
 */
import { compareKo } from "@/lib/compare/messages.ko";
import { messagesKo } from "@/lib/messages.ko";
import { zoneKo } from "@/lib/zone/messages.ko";

const result = zoneKo.result;
const rows = compareKo.rows;

export const alternativeKo = {
  documentTitle: "개발 대안 비교 · CHIGIS",
  title: "개발 대안 비교",
  back: "지도로 돌아가기",
  guide: {
    first: "구역과 개발 조건을 묶어 대안을 만들고, 대안끼리 나란히 봅니다. 겹친 땅과 같은 유산은 한 번만 셉니다.",
    second: "계획은 이 브라우저에만 저장됩니다. 분석할 때 보낸 구역은 서버에 저장되지 않습니다.",
  },
  zoneLink: "구역을 묶어 대안으로 비교하기",
  loading: "계획을 여는 중입니다.",
  meta: {
    loading: "분석 정보를 불러오는 중입니다.",
    failed: "분석 정보를 불러오지 못했습니다.",
    retryName: "분석 정보 다시 시도",
    kept: "저장한 계획은 이 브라우저에 그대로 있습니다.",
  },

  /** 만들 때의 언어로 정하는 기본 이름 */
  names: {
    alternative: (letter: string) => `대안 ${letter}`,
    plan: (number: number) => `계획 ${number}`,
    version: (number: number) => `버전 ${number}`,
  },

  plan: {
    none: "아직 계획이 없습니다. 지도에서 만든 구역을 골라 첫 대안을 만드세요.",
    noZones: "먼저 지도에서 개발 구역을 만드세요.",
    toMap: "지도에서 구역 만들기",
    select: "계획",
    create: "새 계획",
    name: "계획 이름",
    memo: "메모",
    memoNote: "1,000자까지 적습니다.",
    nameRule: zoneKo.list.nameRule,
    export: "파일로 내보내기",
    exportFailed: "파일을 만들지 못했습니다. 다시 시도해 주세요.",
    import: "파일 불러오기",
    remove: "계획 지우기",
    removeConfirm: (name: string) => `‘${name}’ 계획을 지울까요? 이 계획의 버전도 함께 지워집니다.`,
    confirmRemove: "지우기",
    cancel: "취소",
    full: "계획은 10개까지 둡니다. 하나를 지운 뒤에 다시 하세요.",
    saveFailed: "이 브라우저에 저장하지 못했습니다. 파일로 내보내 두세요.",
    empty: "이 계획에는 대안이 없습니다. 지도에서 만든 구역을 골라 대안을 만드세요.",
    created: (name: string) => `‘${name}’ 계획을 만들었습니다.`,
    removed: (name: string) => `‘${name}’ 계획을 지웠습니다.`,
    imported: (name: string) => `파일에서 ‘${name}’ 계획을 불러왔습니다. 지금 대안은 다시 분석해 주세요.`,
  },

  /** 저장해 둔 글을 읽지 못한 계획 */
  unreadable: {
    title: (count: number) => `읽지 못한 계획 ${count}개`,
    note: "저장해 둔 글을 읽지 못해 열지 않았습니다. 지우지 않고 그대로 두었습니다.",
    item: (order: number) => `읽지 못한 계획 ${order}`,
    download: "파일로 받기",
    remove: "지우기",
    downloadName: (order: number) => `파일로 받기: 읽지 못한 계획 ${order}`,
    removeName: (order: number) => `지우기: 읽지 못한 계획 ${order}`,
    removeConfirm: (order: number) => `읽지 못한 계획 ${order}번을 지울까요? 되돌릴 수 없습니다.`,
  },

  importing: {
    tooBig: "파일이 5MB를 넘어 불러오지 않았습니다.",
    readFailed: "파일을 읽지 못했습니다. 다시 골라 주세요.",
    notJson: "읽을 수 있는 JSON 파일이 아니어서 불러오지 않았습니다.",
    notPlan: "CHIGIS 비교 계획 파일이 아니어서 불러오지 않았습니다.",
    newer: "더 새로운 형식의 파일이라 불러오지 못했습니다. 화면을 새로 고친 뒤 다시 해 보세요.",
    badShape: "파일의 모양이 틀려 불러오지 않았습니다.",
    limits: "계획의 한도(대안 6개, 구역 10개, 버전 20개, 이름 50자, 메모 1,000자)를 넘어 불러오지 않았습니다.",
    full: "계획이 이미 10개라 불러오지 않았습니다. 하나를 지운 뒤에 다시 하세요.",
    /** 틀린 곳. 있는 것만 붙인다. */
    version: (order: number) => `${order}번째 버전`,
    alternative: (order: number) => `${order}번째 대안`,
    zone: (order: number) => `${order}번째 구역`,
    where: (parts: string) => `틀린 곳: ${parts}`,
  },

  chooser: {
    legend: (max: number) => `대안에 담을 구역(${max}개까지)`,
    first: "첫 대안 만들기",
    create: "계획 만들기",
    add: "대안 만들기",
    cancel: "취소",
    noneChosen: "구역을 하나 이상 고르세요.",
  },

  /** 예시 계획(계획이 하나도 없을 때). 이름과 메모는 만들 때의 언어로 저장하고 뒤에는 보통 이름처럼 둔다. */
  example: {
    intro:
      "처음이면 예시로 볼 수 있습니다. 실제 개발 계획과 관계없는 가상의 구역으로 만든 대안 셋이고, 값은 지금의 분석 자료로 계산합니다.",
    open: "예시 계획 열기",
    opened: "예시 계획을 열었습니다. ‘분석’을 누르면 값을 계산합니다.",
    planName: "예시 계획(가상)",
    memo: "실제 개발 계획과 관계없는 예시입니다. 구역의 자리와 조건은 지어낸 것입니다.",
    zone1: "가상 구역 1",
    zone2: "가상 구역 2",
    zone2Moved: "가상 구역 2(옮김)",
    both: "두 구역을 함께",
    moved: "구역 2를 옮긴 안",
    onlyZone1: "구역 1만",
  },

  alternative: {
    add: "새 대안",
    full: "대안은 6개까지 만듭니다.",
    edit: "고치기",
    duplicate: "복제",
    setBaseline: "기준안으로",
    remove: "지우기",
    removeConfirm: (name: string) => `‘${name}’ 대안을 지울까요?`,
    confirmRemove: "지우기",
    cancel: "취소",
    /** 단추의 접근성 이름. 보이는 글로 시작한다. */
    buttonName: (action: string, name: string) => `${action}: ${name}`,
    show: (name: string) => `지도에서 보기: ${name}`,
    added: (name: string) => `‘${name}’ 대안을 만들었습니다.`,
    removed: (name: string) => `‘${name}’ 대안을 지웠습니다.`,
  },

  status: {
    none: "아직 분석하지 않음",
    edited: "고친 뒤 다시 분석하지 않음",
    server: "서버의 분석이 바뀌어 다시 분석해야 함",
    invalid: (what: string) => `입력을 확인하세요: ${what}`,
    invalidBuffer: "주변 거리",
  },

  analyze: {
    button: (count: number) => `분석 (${count}개)`,
    progress: (index: number, total: number) => `대안 ${total}개 가운데 ${index}번째를 계산하고 있습니다.`,
    stop: "그만두기",
    retry: "다시 시도",
    upToDate: "분석할 대안이 없습니다.",
    done: "분석을 마쳤습니다.",
    rejected: (count: number) => `분석하지 못한 대안이 ${count}개 있습니다. 표에서 까닭을 확인하세요.`,
    stopped: "분석을 그만두었습니다.",
    halted: "분석을 멈췄습니다.",
    failedTitle: "분석하지 못했습니다",
    failedZone: (name: string) => `구역: ${name}`,
  },

  versions: {
    title: "버전",
    save: "지금 상태를 버전으로 남기기",
    nameLabel: "버전 이름",
    view: "보기",
    restore: "되돌리기",
    empty: "남긴 버전이 없습니다.",
    withoutResult: (count: number) => `지금 값이 아닌 대안 ${count}개는 결과 없이 남습니다. 남길까요?`,
    confirmSave: "남기기",
    cancel: "취소",
    viewing: (name: string) => `‘${name}’ 버전을 보고 있습니다. 여기서는 고칠 수 없습니다.`,
    current: "지금 계획으로",
    restoreConfirm: "지금 대안이 이 버전의 대안으로 바뀝니다. 지금 것을 남기려면 먼저 버전으로 남기세요.",
    confirmRestore: "되돌리기",
    full: (name: string) => `버전은 20개까지 남깁니다. 가장 오래된 ‘${name}’ 버전을 지우고 남길까요?`,
    confirmFull: "지우고 남기기",
    fromFile: "파일에서 불러온 기록",
    savedAt: (when: string) => `남긴 때 ${when}`,
    count: (count: number) => `대안 ${count}개`,
    saved: (name: string) => `‘${name}’ 버전을 남겼습니다.`,
    restored: (name: string) => `‘${name}’ 버전의 대안으로 되돌렸습니다.`,
    analyzed: (id: string, when: string) => `분석 ${id} · ${when}`,
  },

  table: {
    label: "대안 비교표",
    item: "항목",
    noValue: "값 없음",
    baseline: "기준안",
    same: "기준안과 같음",
    diffNote: (name: string) =>
      `작은 글씨는 기준안 ‘${name}’에 견준 차이입니다. 크거나 작다고 더 나은 안이라는 뜻이 아닙니다.`,
    footnote:
      "숫자를 나란히 놓은 것이며 어느 대안이 더 낫다는 뜻이 아닙니다. 위험도가 낮아도 유적이 없다는 뜻이 아닙니다. 환경, 경제성, 교통, 공공성은 다루지 않습니다.",
    pick: "볼 대안",
    sources: "자료 출처",
  },

  groups: {
    size: "규모와 조건",
    risk: "위험도",
    confidence: "데이터 신뢰도",
    uncertainty: "예측 불확실성",
    heritage: "유산",
    impact: "개발 영향",
    checks: "확인할 사항",
    opinion: "의견",
    warnings: "주의",
  },

  rows: {
    zones: result.zoneHeading,
    developmentType: rows.developmentType,
    buffer: rows.buffer,
    area: "합친 면적",
    sumOverlap: "구역 면적의 합과 겹친 면적",
    analyzedShare: rows.analyzedShare,
    classes: rows.classes,
    highShare: rows.highShare,
    highArea: rows.highArea,
    mean: rows.mean,
    max: rows.max,
    zoneHighShare: "구역마다 ‘높음’ 이상 비율",
    typeRisk: rows.typeRisk,
    lowest: rows.lowest,
    highest: rows.highest,
    overlaps: rows.overlaps,
    nearby: rows.nearby,
    nearest: rows.nearest,
    excavation: rows.excavation,
    volume: result.volumeRow,
    overlapRange: rows.overlapRange,
    opinion: "가장 조심스러운 구역의 의견",
    warnings: "살펴볼 점",
  },

  values: {
    named: (name: string, value: string) => `${name}: ${value}`,
    spaced: (name: string, value: string) => `${name} ${value}`,
    notChosen: "고르지 않음",
    sum: (area: string) => `합 ${area}`,
    overlap: (area: string) => `겹침 ${area}`,
    zonesAssumed: (count: number) => `구역 ${count}개는 굴착 면적을 적지 않아 육지 전체로 보았습니다`,
    noDepth: "깊이를 적지 않음",
    zonesWithoutDepth: (count: number) => `깊이를 적지 않은 구역 ${count}개는 빠짐`,
    nearbyCount: compareKo.values.nearbyCount,
    meanMax: compareKo.values.meanMax,
    withKind: compareKo.values.withKind,
    count: compareKo.values.count,
    none: result.none,
    zones: (names: string) => `해당 구역: ${names}`,
    /** 차이의 단위. 비율은 %p, 점수는 점 */
    points: (value: string) => `${value}점`,
    percentPoints: (value: string) => `${value}%p`,
    counts: (value: string) => `${value}개`,
    shareLabel: compareKo.shareLabel,
  },

  notices: {
    area: "대안의 면적이 크게 달라 비율만으로 비교하기 어렵습니다. 면적과 함께 보세요.",
    buffer: "주변 거리가 서로 달라 주변의 값은 나란히 보기 어렵습니다.",
  },

  edit: {
    title: (name: string) => `${name} 고치기`,
    close: messagesKo.panel.close,
    name: "대안 이름",
    zones: "구역",
    zoneName: "구역 이름",
    removeZone: "빼기",
    removeZoneName: (name: string) => `빼기: ${name}`,
    lastZone: "대안에는 구역이 하나 이상 있어야 해서 마지막 구역은 뺄 수 없습니다.",
    addHeading: "지도의 구역 더하기",
    addButton: "고른 구역 더하기",
    noMapZones: "지도에 만든 구역이 없습니다.",
    zonesFull: "구역은 10개까지 담습니다.",
    applyHeading: "모든 구역에 같은 조건 넣기",
    applyNote: "적은 칸만 모든 구역에 넣고, 빈 칸은 그대로 둡니다.",
    apply: "모든 구역에 넣기",
    applied: (count: number) => `구역 ${count}개에 넣었습니다.`,
    nothingToApply: "넣을 칸을 적어 주세요.",
  },

  map: {
    picker: "지도에 보일 대안",
    description:
      "대안의 구역을 위험도 위에 그린 지도입니다. 진한 선은 고른 대안, 가는 회색 선은 다른 대안의 구역입니다. 지도에 초점이 있을 때 방향키로 옮기고 더하기와 빼기 키로 확대와 축소를 합니다.",
    loading: "지도를 불러오는 중입니다.",
    keptReadable: "표와 글은 그대로 볼 수 있습니다.",
    basemap: {
      text: "배경지도 서버에 연결할 수 없어 단색 배경으로 표시합니다. 다른 것은 그대로 쓸 수 있습니다.",
      retry: "다시 시도",
      retrying: "확인 중",
      retryFailed: "다시 시도했지만 아직 연결되지 않았습니다.",
    },
    legendRisk: "위험도",
    selected: "고른 대안의 구역",
    others: "다른 대안의 구역",
  },

  /** 위험도 등급 1–5의 이름. 서버의 이름과 같다. */
  levels: ["매우 낮음", "낮음", "보통", "높음", "매우 높음"],

  /** 유산 유형의 이름(서버 `TYPE_NAMES`) */
  types: {
    tomb: "고분·묘",
    buddhist: "불교유산",
    fortress: "성곽·관아",
    living: "생활·생산·기타",
  },

  /** 확인할 사항의 제목(서버 `CHECK_TITLES`) */
  checks: {
    area_threshold: "영향진단 대상 면적 기준",
    designated_overlap: "지정·보호구역과 겹침",
    preservation_area: "역사문화환경 보존지역",
    buried_heritage_area: "매장유산 유존지역·고시 구역",
  },

  /** 조사 우선순위 의견(서버 `RECOMMENDATION_TEXTS`) */
  opinions: {
    consult_first: "계획을 확정하기 전에 관할 기관과 먼저 협의하는 것이 좋겠습니다.",
    onsite_review_first: "계획 단계에서 전문가의 현장 확인을 우선 검토하세요.",
    onsite_review_with_layout: "배치를 검토할 때 현장 확인을 함께 검토하세요.",
    no_strong_signal: "지금 자료에서 두드러진 신호는 없습니다. 유산이 없다는 뜻은 아닙니다.",
  },

  /**
   * 주의 문장(서버 `zone/texts.py`, `alternatives/texts.py`). 구역이 하나인 대안은 구역 분석의 말,
   * 여럿이면 "대안의 구역"의 말을 쓴다. 면적과 비율은 화면이 저장해 둔 값으로 다시 적는다.
   */
  warnings: {
    single: {
      zone_smaller_than_cell:
        "구역이 격자 한 칸(1만㎡)보다 작아 결과가 대략적입니다. 격자 크기는 계산 단위이며 위치 정확도를 뜻하지 않습니다.",
      zone_partly_water: (area: string) =>
        `구역에 분석하지 않은 수면이 ${area}㎡ 있습니다. 이 면적은 분석에서 빠졌으며, 수면이라 분석하지 않았다는 뜻일 뿐 유산이 없다는 뜻이 아닙니다.`,
      zone_partly_outside: (area: string, share: string) =>
        `구역의 ${area}㎡(${share})가 분석 범위(경주시) 밖에 있어 안쪽만 분석했습니다.`,
      far_from_known_sites:
        "구역에서 3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 이런 곳에서는 낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 확인하세요.",
    },
    several: {
      zone_smaller_than_cell:
        "대안의 구역을 합친 면적이 격자 한 칸(1만㎡)보다 작아 결과가 대략적입니다. 격자 크기는 계산 단위이며 위치 정확도를 뜻하지 않습니다.",
      zone_partly_water: (area: string) =>
        `대안의 구역에 분석하지 않은 수면이 ${area}㎡ 있습니다. 이 면적은 분석에서 빠졌으며, 수면이라 분석하지 않았다는 뜻일 뿐 유산이 없다는 뜻이 아닙니다.`,
      zone_partly_outside: (area: string, share: string) =>
        `대안의 구역 가운데 ${area}㎡(${share})가 분석 범위(경주시) 밖에 있어 안쪽만 분석했습니다.`,
      far_from_known_sites:
        "대안의 구역에서 3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 이런 곳에서는 낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 확인하세요.",
    },
    overlap: (area: string) =>
      `구역끼리 ${area}㎡ 겹칩니다. 합친 면적에는 한 번만 넣었지만, 굴착 예상 면적과 부피에는 두 번 들어갈 수 있습니다.`,
    depthMissing: (count: number) => `굴착 깊이를 적지 않은 구역 ${count}개는 굴착 부피에서 빠졌습니다.`,
    outsideShare: (percent: string) => `${percent}%`,
    almostAll: "99.9% 초과",
  },
} as const;
