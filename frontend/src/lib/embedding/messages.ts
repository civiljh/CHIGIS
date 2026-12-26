/** 위성 임베딩 비교 묶음의 문구. 값을 읽는 순간의 언어로 준다. */
import { localized } from "@/lib/i18n/localized";
import { embeddingEn } from "./messages.en";
import { embeddingKo } from "./messages.ko";

export const embeddingMessages = localized(embeddingKo, embeddingEn);
