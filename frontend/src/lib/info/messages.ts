/** "정보" 패널의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { infoEn } from "./messages.en";
import { infoKo } from "./messages.ko";

export const infoMessages = localized(infoKo, infoEn);
