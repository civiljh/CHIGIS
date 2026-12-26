/** 주소 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { addressEn } from "./messages.en";
import { addressKo } from "./messages.ko";

export const addressMessages = localized(addressKo, addressEn);
