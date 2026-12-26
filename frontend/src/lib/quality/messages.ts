/** 자료 품질 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { qualityEn } from "./messages.en";
import { qualityKo } from "./messages.ko";

export const qualityMessages = localized(qualityKo, qualityEn);
