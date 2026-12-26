/** 과거 지도의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { historyEn } from "./messages.en";
import { historyKo } from "./messages.ko";

export const historyMessages = localized(historyKo, historyEn);
