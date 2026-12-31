/** 과거 지도의 문구. 지도 이름, 위치 차이, 설명, 출처는 서버 응답의 값을 그대로 쓴다. */
import { messagesKo } from "@/lib/messages.ko";

export const historyKo = {
  legend: "과거 지도",
  about: [
    "과거의 지형과 공간 환경을 참고하고 비교하기 위한 역사 자료입니다. 네 도엽의 여백에는 모두 저작권 소유자가 조선총독부, 인쇄·발행자가 육지측량부로 적혀 있습니다.",
    "이 지도를 보여 주는 것은 식민지 통치 기관이나 그 정책을 지지한다는 뜻이 아닙니다.",
    "화면에 겹쳐 보고 연구에 참고하는 자료입니다. 지금의 공식 측량 자료를 대신하지 않으며, 유적이 있다고 확정하는 근거로 쓰지 않습니다.",
  ],
  /** `years`는 "1936–1937", `name`은 "1:50,000 지형도" */
  mapName: (years: string, name: string) => `${years}년에 고친 ${name}`,
  opacity: messagesKo.analysis.opacity,
  opacityName: `과거 지도 ${messagesKo.analysis.opacity}`,
  opacityValue: messagesKo.analysis.opacityValue,
  coverage: (median: string, max: string, covered: string) =>
    `위치 차이는 보통 ${median}(최대 ${max})이며, 분석한 땅의 ${covered}를 덮습니다.`,
  hidesResults: `분석 결과가 과거 지도를 가립니다. ${messagesKo.analysis.legend}의 ${messagesKo.analysis.opacity}를 낮추거나 '${messagesKo.analysis.options.none}'을 고르면 잘 보입니다. 과거 지도를 켜면 분석 색이 범례와 조금 달라 보이므로, 등급은 격자를 눌러 확인해 주세요.`,
  tooFar: "지금 축척에서는 과거 지도가 보이지 않습니다. 확대해 주세요.",
  tileError: "과거 지도의 일부를 받지 못했습니다.",
  tileRetry: "다시 받기",
  tileRetryName: "과거 지도 다시 받기",
  sheet: (nameKo: string, name: string) => `${nameKo}(${name})`,
  /** `issued`는 도엽 여백의 발행일을 화면의 날짜 모양으로 적은 것. 모르면 빼고 적는다. */
  sheetYears: (surveyed: number, revised: number, issued?: string) =>
    issued === undefined
      ? `${surveyed}년 측도, ${revised}년 수정`
      : `${surveyed}년 측도, ${revised}년 수정, ${issued} 발행`,
  original: "원본 보기",
  source: "출처",
  license: "이용 조건",
  retrieved: "받은 날",
  loadFailed: "과거 지도를 불러오지 못했습니다.",
  retry: "다시 시도",
  retryName: "과거 지도 다시 시도",
};
