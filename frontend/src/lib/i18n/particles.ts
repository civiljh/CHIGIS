/**
 * 한국어 조사. 한국어 사전의 문장이 받은 낱말에 스스로 붙인다(영어 사전의 문장에는 조사가 없다).
 * 사전이 가져오는 곳이라 다른 모듈을 가져오지 않는다.
 */

/** 받침이 있으면 "을", 없으면 "를" */
export function withObjectParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1);
  if (code < 0xac00 || code > 0xd7a3) return `${word}을(를)`;
  return `${word}${(code - 0xac00) % 28 === 0 ? "를" : "을"}`;
}

/** 받침이 있으면 "은", 없으면 "는". 한글이 아닌 글자로 끝나면 둘 다 적는다. */
export function withTopicParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1);
  // 빈 문자열의 `NaN`도 여기에 든다.
  if (!(code >= 0xac00 && code <= 0xd7a3)) return `${word}은(는)`;
  return `${word}${(code - 0xac00) % 28 === 0 ? "는" : "은"}`;
}

/** 받침이 없거나 ㄹ 받침이면 "로", 다른 받침이면 "으로". 한글이 아닌 끝에는 "로"를 붙인다. */
export function withDirectionParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1);
  if (code < 0xac00 || code > 0xd7a3) return `${word}로`;
  const final = (code - 0xac00) % 28;
  return `${word}${final === 0 || final === 8 ? "로" : "으로"}`;
}
