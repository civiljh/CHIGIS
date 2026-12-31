/** 공통 표시 요소의 영어 문구 */
import type { Shape } from "@/lib/i18n/localized";
import type { uiKo } from "./messages.ko";

export const uiEn: Shape<typeof uiKo> = {
  levelOf: (level: number) => `Level ${level} of 5`,
  noticeInfo: "Note",
  noticeWarn: "Caution",
  limitedEvidence: "Limited evidence",
};
