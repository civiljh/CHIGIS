/** 구역 비교 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { compareEn } from "./messages.en";
import { compareKo } from "./messages.ko";

export const compareMessages = localized(compareKo, compareEn);
