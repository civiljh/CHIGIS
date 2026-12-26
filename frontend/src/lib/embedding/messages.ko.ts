/** 위성 임베딩 비교 묶음의 문구. 방법 이름, 채택 기준, 결과 문장, 주의할 점은 서버의 글을 그대로 보인다. */
export const embeddingKo = {
  title: "사전학습 위성 모델로 바꿔 본 결과",
  /** 채택 판정(`adoption`)에 따라 고르는 짧은 말. 결과를 받은 뒤에 보인다. */
  summary: {
    unmet: "기준을 충족하지 않아 지수는 바꾸지 않았습니다.",
    met: "충족했지만 공식 지수에는 아직 쓰지 않습니다.",
  },
  loading: "불러오는 중입니다.",
  failed: "비교 결과를 불러오지 못했습니다.",
  retryName: "사전학습 위성 모델 결과 다시 시도",
  otherAnalysis: (id: string) => `지금 분석이 아닌 ${id}로 비교한 결과입니다.`,
  replaced: (year: string, resolution: string, sites: string) =>
    `환경 유사도를, 구글의 AlphaEarth 위성 임베딩(${year}년, ${resolution})과 지정유산 ${sites}건의 위치로 학습한 분류기의 값으로 바꾸고, 지금 방식과 같은 공간 블록 검증으로 견주었습니다.`,
  shareMeaning: "비율은 빼 놓은 유산 가운데 그 면적에 들어온 비율이며 확률이 아닙니다.",
  /** 방법마다 서버의 설명을 적는 목록의 제목 */
  methods: "견준 방법",
  scope: (buffer: string) => `아래 두 표는 빼 놓은 유산에서 ${buffer} 안에 있는 유산까지 빼고 계산한 결과입니다.`,
  noTables: (buffer: string) => `빼 놓은 유산에서 ${buffer} 안에 있는 유산까지 빼고 계산한 결과가 없어 표를 보일 수 없습니다.`,
  kind: { legend: "표에 보일 점수", full: "전체 지수", environment_only: "환경 요소만" },
  method: "방법",
  /** 채택 기준을 적용하지 않는 방법의 이름 뒤에 붙인다(서버의 이름에 이미 있으면 붙이지 않는다). */
  reference: "(참고)",
  source: {
    heading: "자료 출처와 이용 조건",
    license: (license: string) => `이용 조건: ${license}`,
    link: "배포 페이지",
  },
};
