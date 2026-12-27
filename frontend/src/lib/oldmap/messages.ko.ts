/**
 * "옛 지도에서 읽은 땅 쓰임" 화면과 그 화면으로 가는 링크의 문구. 종류 이름, 범례 원문, 한계, 출처는
 * 서버가 준 그대로 보인다. 라벨을 AI가 읽었으므로 비율을 "정확도"라고 부르지 않는다.
 */
export const oldmapKo = {
  title: "옛 지도에서 읽은 땅 쓰임",
  documentTitle: "옛 지도에서 읽은 땅 쓰임 · CHIGIS",
  /** 지도 화면의 "정보"와 과거 지도 묶음에서 이 화면을 여는 링크 */
  link: "옛 지도에서 읽은 땅 쓰임",
  back: "지도로 돌아가기",
  guide:
    "1936–1937년에 고친 1:50,000 지형도의 기호를 AI가 읽어 100m 칸마다 땅 쓰임을 나누고 지금과 견주었습니다. 위험도 계산에는 쓰지 않습니다.",
  loading: "불러오는 중입니다.",
  failed: "옛 지도를 읽은 결과를 불러오지 못했습니다.",
  retryName: "옛 지도를 읽은 결과 다시 시도",
  notMade: {
    before: "옛 지도를 읽은 결과를 아직 만들지 않았습니다. 서버에서 ",
    command: "python -m chigis.oldmap",
    after: "을 실행하면 볼 수 있습니다.",
  },

  map: {
    description:
      "지도에 초점이 있을 때 방향키로 옮기고 더하기와 빼기 키로 확대와 축소를 합니다. Enter를 누르면 지도 가운데 칸의 값을 '누른 자리'에 적습니다.",
    loading: "지도를 불러오는 중입니다.",
    keptReadable: "패널의 표와 글은 그대로 볼 수 있습니다.",
    basemap: {
      text: "배경지도 서버에 연결할 수 없어 단색 배경으로 표시합니다. 다른 것은 그대로 쓸 수 있습니다.",
      retry: "다시 시도",
      retrying: "확인 중",
      retryFailed: "다시 시도했지만 아직 연결되지 않았습니다.",
    },
  },

  view: {
    heading: "보기",
    mode: "보는 지도",
    old: "옛 땅 쓰임",
    now: "지금의 땅",
    change: "변화",
    show: "지도에 보이기",
    picture: "옛 지도 그림",
    opacity: "불투명도",
    opacityName: "옛 지도 그림 불투명도",
    opacityValue: (percent: number) => `${percent}%`,
    pictureCovers: "그림을 켜면 칸의 색이 범례와 다르게 보입니다.",
    pictureApart: "그림과 칸이 수십 m 어긋나 보일 수 있습니다.",
    noPicture: "옛 지도 그림을 서버에서 만들지 않아 보이지 않습니다. 다른 것은 그대로 쓸 수 있습니다.",
    pictureFailed: "옛 지도 그림의 정보를 불러오지 못했습니다. 다른 것은 그대로 쓸 수 있습니다.",
    pictureRetryName: "옛 지도 그림 정보 다시 시도",
    retry: "다시 시도",
    symbols: "기호 점 (줌 12부터 보임)",
    symbolsTooFar: "지금은 멀어서 기호 점이 보이지 않습니다. 지도를 더 확대하세요.",
  },

  tiles: {
    land: "땅 쓰임 지도의 일부를 불러오지 못했습니다.",
    landRetryName: "땅 쓰임 지도 다시 받기",
    symbols: "기호 점의 일부를 불러오지 못했습니다.",
    symbolsRetryName: "기호 점 다시 받기",
    picture: "옛 지도 그림의 일부를 불러오지 못했습니다.",
    pictureRetryName: "옛 지도 그림 다시 받기",
    retry: "다시 받기",
  },

  legend: {
    heading: "범례",
    cells: (count: string) => `${count}칸`,
    original: "지도 범례",
    fewTests: "시험 칸이 적어 판단하기 어려움",
    hatch: "흰 빗금: 확실함이 낮은 칸",
    countsNote: "칸 수는 지도에 보인 수이며 시 전체의 비율이 아닙니다.",
    nowNote: "지금의 땅은 ESA WorldCover 2021에서 그 칸에 가장 넓은 것입니다.",
    changeNote: "변화는 확실함이 '높음'인 칸만 보입니다.",
    symbols: "기호 점 (AI가 지도에서 찾은 자리)",
    found: (count: string) => `${count}곳 찾음`,
  },

  city: {
    heading: "시 전체",
    intro: (cells: string) => `AI가 읽은 무작위 칸 ${cells}곳으로 쟀습니다.`,
    basis: (read: string) => `비율은 그 가운데 종류를 읽은 ${read}곳에 대한 것이고, 괄호와 선은 90% 범위입니다.`,
    ambiguous: (count: string) => `${count}곳은 둘 이상으로 읽을 수 있었습니다.`,
    oldCaption: "옛 땅 쓰임의 비율",
    use: "옛 땅 쓰임",
    share: "비율 (90% 범위)",
    became: "그때의 땅은 지금 무엇이 되었나",
    becameNote: "칸이 30곳 이상인 옛 쓰임만 비율을 적고, 나머지는 칸 수만 적습니다.",
    becameCaption: (name: string, cells: string) => `옛 쓰임이 ${name}인 칸 ${cells}곳`,
    nowUse: "지금의 땅",
  },

  test: {
    heading: "얼마나 맞나",
    summary: (cells: string, matched: string, share: string, range: string) =>
      `시험 칸 ${cells}곳 가운데 ${matched}곳(${share}, 90% 범위 ${range})에서 AI가 그림만 보고 읽은 것과 같았습니다.`,
    unread: (total: string, unread: string) => `시험 칸 ${total}곳 가운데 ${unread}곳은 읽지 못해 뺐습니다.`,
    sure: (cells: string, matched: string, share: string, range: string) =>
      `라벨이 확실한 ${cells}곳만 보면 ${matched}곳(${share}, 90% 범위 ${range})입니다.`,
    baselines: "견줄 기준 (읽은 칸 모두)",
    method: "방법",
    same: "같은 비율 (90% 범위)",
    thisMethod: "이 화면의 지도",
    terrainOnly: "지형만 쓴 분류기",
    mostCommon: "가장 흔한 종류로만 답하기",
    levels: "확실함 세 단계",
    level: "확실함",
    matched: "같은 칸",
    total: "시험 칸",
    matrix: "혼동표",
    matrixCaption: "줄은 AI가 읽은 라벨, 칸은 지도가 보인 종류입니다.",
    matrixCorner: "라벨 / 지도",
    symbols: "기호별 결과",
    symbolsNote: "'맞은 비율'은 찾은 것 가운데 라벨과 같은 비율, '찾은 비율'은 라벨 가운데 찾은 비율입니다. 괄호는 90% 범위입니다.",
    symbol: "기호",
    labels: "라벨",
    precision: "맞은 비율",
    recall: "찾은 비율",
    dots: "지도에 점",
    dotsShown: "보임",
    dotsHidden: "숨김",
    tooFew: "라벨이 적어 판단하지 않음",
  },

  spot: {
    heading: "누른 자리",
    hint: "지도의 칸을 누르면 그 칸의 값을 적습니다.",
    center: "지도 가운데 칸 보기",
    nothing: "이 자리에는 옛 지도에서 읽은 칸이 없습니다.",
    waiting: "땅 쓰임 지도를 불러오는 중입니다. 잠시 뒤 다시 누르세요.",
    unavailable: "땅 쓰임 지도를 불러오지 못해 이 자리의 값을 알 수 없습니다.",
    old: "옛 땅 쓰임",
    level: "확실함",
    now: "지금의 땅",
    change: "변화",
    noChange: "확실함이 '높음'이 아니어서 변화를 판단하지 않습니다.",
    outlined: "지도에 테두리로 표시한 100m 칸입니다.",
  },

  about: {
    heading: "알아 둘 것과 출처",
    notes: "알아 둘 것",
    labels: "라벨",
    unreviewed: "AI가 읽었습니다. 전문가의 검수를 받지 않았습니다.",
    reviewed: "AI가 읽고 전문가가 검수했습니다.",
    labelCounts: (train: string, test: string, windows: string, random: string) =>
      `학습 칸 ${train}곳, 시험 칸 ${test}곳, 시험 창 ${windows}곳, 무작위 칸 ${random}곳`,
    model: "모형",
    modelValue: (name: string, parameters: string) => `${name} (가중치 ${parameters}개)`,
    source: "출처",
    license: "이용 조건",
  },
};
