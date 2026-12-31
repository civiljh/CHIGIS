/** 공통 표시 요소의 문구 */
export const uiKo = {
  /** 색 칸의 색과 함께 화면 낭독기에 알리는 등급 */
  levelOf: (level: number) => `5단계 중 ${level}단계`,
  noticeInfo: "안내",
  noticeWarn: "주의",
  limitedEvidence: "근거 부족",
} as const;
