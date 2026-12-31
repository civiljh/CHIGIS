import { withDirectionParticle, withObjectParticle } from "@/lib/i18n/particles";

/**
 * 격자 점수의 근거 화면과 검증 방법 안내의 문구.
 * 용어 기준: docs/KNOWN_LIMITATIONS.md, docs/DECISIONS/0004-risk-index.md
 */
export const evidenceKo = {
  heading: "점수의 근거",

  /** 선택한 격자 요약의 격자 ID 옆 */
  copy: {
    button: "격자 ID 복사",
    copied: "격자 ID를 복사했습니다.",
    failed: "격자 ID를 복사하지 못했습니다. 격자 ID를 직접 선택해 복사해 주세요.",
  },

  /** 근거에 필요한 분석 정보를 아직 받지 못했을 때 */
  meta: {
    loading: "점수의 근거를 불러오는 중입니다.",
    failed: "점수의 근거를 보일 수 없습니다.",
  },

  sections: {
    types: "유형별 결과와 근거",
    confidence: "신뢰도에서 감점된 이유",
    terrain: "지형 값",
    missing: "계산에 쓰지 못한 자료",
    sources: "한계와 출처",
  },

  types: {
    listLabel: "유산 유형별 점수",
    overall: "종합 위험도는 네 유형의 점수를 유산 수에 따라 가중 평균한 뒤 경주시 안의 순위로 바꾼 값입니다.",
    show: "근거 보기",
    average: (names: string) => `${withObjectParticle(names)} 같은 비중으로 평균한 뒤 경주시 안의 순위로 바꾼 값입니다.`,
    single: (name: string) => `${name}만으로 계산해 경주시 안의 순위로 바꾼 값입니다.`,
    smallSample: (count: string) => `지정유산이 ${count}건뿐이라 거리만으로 계산했습니다.`,
    rankOnly: "점수는 경주시 안의 순위입니다.",
  },

  environment: {
    below: (max: string) => `${max} 미만`,
    atLeast: (min: string) => `${min} 이상`,
    between: (min: string, max: string) => `${min} 이상 ${max} 미만`,
    shares: (site: string, area: string, range: string) =>
      `이 유형 유산의 ${site}, 시 면적의 ${area}가 같은 구간(${range})에 있습니다.`,
    sharesNoRange: (site: string, area: string) => `이 유형 유산의 ${site}, 시 면적의 ${area}가 같은 구간에 있습니다.`,
    rangeOnly: (range: string) => `구간 ${range}`,
    noData: "비교할 자료가 없습니다.",
    more: "유산이 상대적으로 많은 조건",
    less: "유산이 상대적으로 적은 조건",
    same: "차이가 없는 조건",
    siteBar: "유산",
    areaBar: "시 면적",
    boundaryNote: "반올림한 값이라 구간의 끝과 같게 보입니다.",
  },

  proximity: {
    nearest: (distance: string) => `같은 유형에서 가장 가까운 유산까지 ${distance}`,
    overlaps: "이 격자가 같은 유형 유산의 구역과 겹칩니다.",
    farNote: "가까이에 알려진 유산이 없다는 이유로 낮아진 점수일 수 있습니다.",
    farNoteEnvironment: "환경 유사도를 함께 보세요.",
  },

  rule: {
    grade: (grade: number) => `5단계 가운데 ${grade}등급`,
    hint: "5에 가까울수록 그 연구에서 유적이 많던 조건입니다.",
    source: "출처",
    caveat:
      "울산 선사 생활유적 연구의 규칙이며 신라 유산에 맞춘 것이 아닙니다. 지정유산으로는 효과를 확인하지 못했습니다.",
  },

  confidence: {
    intro: "100점에서 아래 감점을 뺀 값이 데이터 신뢰도입니다.",
    caption: "신뢰도 감점 내역",
    reason: "감점 이유",
    points: "감점",
    remaining: "남은 점수",
    start: "시작",
    total: "데이터 신뢰도",
    city: "시 전체에 해당",
    cell: "이 격자에 해당",
    none: "감점 없음",
    mismatch: "감점의 합이 점수와 맞지 않아 빼 나가는 과정은 보이지 않습니다.",
    rule: "감점 폭은 측정값이 아니라 공개한 판단 규칙입니다.",
    correlation:
      "위험도와 신뢰도는 따로 계산하지만 둘 다 알려진 유산까지의 거리를 쓰기 때문에 함께 높아지는 경향이 있습니다.",
    count: (count: number) => `감점 ${count}개`,
  },

  terrain: {
    source: (title: string) => `원본: ${title}`,
  },

  missing: {
    note: "값을 추정해 채우지 않았습니다.",
    empty: "계산에 쓰지 못한 자료로 따로 적힌 것이 없습니다.",
    count: (count: number) => `${count}가지`,
  },

  sources: {
    limitations: "한계",
    datasets: "이 격자에 쓴 자료",
    retrieved: (date: string) => `수집 ${date}`,
    noRetrieved: "수집 기록 없음",
    noAttribution: "표기할 출처 문구가 없습니다.",
    analysis: "분석 정보",
    analysisId: "분석 ID",
    analyzedOn: "분석한 날짜",
    modelVersion: "모델 버전",
  },

  validation: {
    heading: "얼마나 맞는지 확인한 방법",
    notDone: "이 분석은 검증을 하지 않고 만들었습니다.",
    method: (method: string, sites: string, blocks: string) =>
      `확인 방법은 ‘${method}’이며, 유산 ${sites}건을 유산이 있는 블록 ${blocks}곳으로 나눠 확인했습니다.`,
    procedure: (buffer: string) =>
      `블록마다 그 안의 유산과, 그 유산에서 ${buffer} 안에 있는 유산까지 숨기고 계산해, 그 블록의 유산이 점수가 높은 땅에 들어왔는지 봤습니다.`,
    procedureNoBuffer: "블록마다 그 안의 유산을 숨기고 계산해, 그 블록의 유산이 점수가 높은 땅에 들어왔는지 봤습니다.",
    mainHeading: "숨긴 유산이 들어온 비율",
    mainCaption: (interval: string) =>
      `점수 상위 면적에 숨긴 유산이 들어온 비율입니다. 아래 줄은 ${interval}% 범위입니다.`,
    farHeading: "알려진 유산이 가까이 없을 때",
    farCaption: (area: string, interval: string) =>
      `알려진 유산이 가까이 없을 때 상위 ${area} 면적에 들어온 비율입니다. 아래 줄은 ${interval}% 범위입니다.`,
    farExplain: "숨긴 유산에서 이 거리 안에 있는 유산까지 빼고 계산한 결과입니다.",
    random: (percent: string) => `무작위로 고르면 ${percent}입니다.`,
    belowRandom: "무작위보다 낮음",
    findings: "결과 해석",
    caveats: "주의할 점",
    noValue: "값 없음",
    columns: {
      area: "상위 면적",
      distance: "뺀 거리",
      full: "전체 지수",
      proximity: "근접도만 쓴 경우",
      random: "무작위",
      environment: "환경 유사도만 쓴 경우",
    },
  },

  /** 환경 유사도를 기계학습 모델로 바꿔 확인한 결과. 위험도에는 쓰지 않는다. */
  comparison: {
    heading: "기계학습 모델로 바꿔 본 결과",
    /** 접혀 있을 때도 보이는 짧은 말 */
    summary: "위험도에 쓰지 않음",
    replaced: (models: string) => `환경 유사도를 ${withDirectionParticle(models)} 바꿔 같은 방법으로 확인했습니다.`,
    notUsed: "지금 보이는 위험도에는 이 모델들을 쓰지 않았습니다.",
    scope: (buffer: string) => `아래 두 표는 숨긴 유산에서 ${buffer} 안에 있는 유산까지 빼고 계산한 전체 지수의 결과입니다.`,
    noTables: (buffer: string) => `숨긴 유산에서 ${buffer} 안에 있는 유산까지 빼고 계산한 결과가 없어 표를 보일 수 없습니다.`,
    tableHeading: (area: string) => `상위 ${area} 면적에 들어온 유산의 비율`,
    columns: {
      model: "모델",
      captured: (interval: string) => `비율과 ${interval}% 범위`,
      difference: (interval: string) => `지금 방식과의 차이(%p)와 ${interval}% 범위`,
    },
    /** 부호를 붙인 차이. 음수가 섞이므로 `–`가 아니라 `~`로 잇는다. */
    points: (value: string) => `${value}%p`,
    pointsRange: (low: string, high: string) => `${low}~${high}%p`,
    baseline: "기준",
    noDifference: "차이가 있다고 말할 수 없음",
    spread:
      "범위가 0을 벗어나도, 난수 시작값만 바꿨을 때 달라지는 폭보다 작은 차이는 모델의 차이로 읽지 않습니다. 폭은 아래 해석에 있습니다.",
    adoption: {
      heading: "채택 기준",
      result: (name: string, verdict: string) => `${name}: ${verdict}`,
      met: "충족함",
      unmet: "충족하지 않음",
      notApplied: "충족해도 이번 분석에는 적용하지 않았습니다.",
    },
  },
} as const;
