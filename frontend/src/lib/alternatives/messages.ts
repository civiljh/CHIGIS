/** 개발 대안 비교 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { alternativeEn } from "./messages.en";
import { alternativeKo } from "./messages.ko";

export const alternativeMessages = localized(alternativeKo, alternativeEn);
