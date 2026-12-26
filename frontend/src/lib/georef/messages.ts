/** 위치 맞춤 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { georefEn } from "./messages.en";
import { georefKo } from "./messages.ko";

export const georefMessages = localized(georefKo, georefEn);
