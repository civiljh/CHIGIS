/** 과거 지도의 문구. 지도 이름, 위치 차이, 설명, 출처는 서버 응답의 값을 그대로 쓴다. */
import { messages } from "@/lib/messages.ko";

export const historyMessages = {
  legend: "과거 지도",
  /** `years`는 "1936–1937", `name`은 "1:50,000 지형도" */
  mapName: (years: string, name: string) => `${years}년에 고친 ${name}`,
  opacity: messages.analysis.opacity,
  opacityName: `과거 지도 ${messages.analysis.opacity}`,
  opacityValue: messages.analysis.opacityValue,
  coverage: (median: string, max: string, covered: string) =>
    `위치 차이는 보통 ${median}(최대 ${max})이며, 분석한 땅의 ${covered}를 덮습니다.`,
  hidesResults: `분석 결과가 과거 지도를 가립니다. ${messages.analysis.legend}의 ${messages.analysis.opacity}를 낮추거나 '${messages.analysis.options.none}'을 고르면 잘 보입니다. 과거 지도를 켜면 분석 색이 범례와 조금 달라 보이므로, 등급은 격자를 눌러 확인해 주세요.`,
  tooFar: "지금 축척에서는 과거 지도가 보이지 않습니다. 확대해 주세요.",
  tileError: "과거 지도의 일부를 받지 못했습니다.",
  tileRetry: "다시 받기",
  tileRetryName: "과거 지도 다시 받기",
  details: "자세한 설명",
  sheet: (nameKo: string, name: string) => `${nameKo}(${name})`,
  sheetYears: (surveyed: number, revised: number) => `${surveyed}년 측도, ${revised}년 수정`,
  original: "원본 보기",
  source: "출처",
  license: "이용 조건",
  retrieved: "받은 날",
  loadFailed: "과거 지도를 불러오지 못했습니다.",
  retry: "다시 시도",
  retryName: "과거 지도 다시 시도",
};
