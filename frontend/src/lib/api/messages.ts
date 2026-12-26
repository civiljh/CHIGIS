/** 서버 통신 오류 문장. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { apiEn } from "./messages.en";
import { apiKo } from "./messages.ko";

export const apiMessages = localized(apiKo, apiEn);
