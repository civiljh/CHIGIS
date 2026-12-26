/** 인쇄용 사전 검토 보고서의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { reportEn } from "./messages.en";
import { reportKo } from "./messages.ko";

export const reportMessages = localized(reportKo, reportEn);
