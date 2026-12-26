/** 영어 문장 속에 남는 한국어 자료(주소, 동·리 이름, 예시)를 `lang="ko"`로 감싼다. */
import { Fragment, type ReactNode } from "react";
import type { Language } from "./language";

/** 한글로 시작해 한글이나 숫자로 끝나는 덩어리. 사이의 숫자, 붙임표, 빈칸(`황남동 118-4`)까지 함께 묶는다. */
const KOREAN = /([가-힣ㄱ-ㅎㅏ-ㅣ](?:[가-힣ㄱ-ㅎㅏ-ㅣ0-9\- ]*[가-힣ㄱ-ㅎㅏ-ㅣ0-9])?)/;

/** 한국어 화면은 문서 전체가 한국어라 그대로 둔다. */
export function mixedText(text: string, language: Language): ReactNode {
  if (language === "ko") return text;
  // 잡는 괄호가 하나인 정규식으로 나누면 홀수 번째가 한국어 덩어리다.
  return text.split(KOREAN).map((part, index) =>
    index % 2 === 1 ? (
      <span key={index} lang="ko">
        {part}
      </span>
    ) : (
      <Fragment key={index}>{part}</Fragment>
    ),
  );
}
