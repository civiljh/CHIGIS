/** 영어 문장에서 수에 맞는 낱말을 고른다. 하나일 때만 단수이고, 수는 숫자 그대로 쓴다. */
export const plural = (count: number | string, one: string, many: string): string =>
  Number(count) === 1 ? one : many;
