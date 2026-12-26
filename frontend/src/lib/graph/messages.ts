/** 관계 찾아보기 화면의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { graphEn } from "./messages.en";
import { graphKo } from "./messages.ko";

export const graphMessages = localized(graphKo, graphEn);
