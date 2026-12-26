/** 점수의 근거와 검증 안내의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { evidenceEn } from "./messages.en";
import { evidenceKo } from "./messages.ko";

export const evidenceMessages = localized(evidenceKo, evidenceEn);
