/** 화면 공통 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { messagesEn } from "./messages.en";
import { messagesKo } from "./messages.ko";

export const messages = localized(messagesKo, messagesEn);
