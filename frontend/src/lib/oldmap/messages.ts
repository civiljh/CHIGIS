/** 옛 지도 읽기 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { oldmapEn } from "./messages.en";
import { oldmapKo } from "./messages.ko";

export const oldmapMessages = localized(oldmapKo, oldmapEn);
