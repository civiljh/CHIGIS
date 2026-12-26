/** 공통 표시 요소의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { uiEn } from "./messages.en";
import { uiKo } from "./messages.ko";

export const uiMessages = localized(uiKo, uiEn);
