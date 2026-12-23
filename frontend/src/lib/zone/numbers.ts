// 쉼표는 세 자리 묶음("12,000")만 받는다. `Number()`는 "1e3", "0x10"도 숫자로 읽어 쓰지 않는다.
const NUMBER = /^[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$/;

/** 입력칸의 숫자. 빈칸은 null, 숫자로 읽을 수 없으면 undefined */
export function parseNumber(text: string): number | null | undefined {
  const trimmed = text.trim();
  if (trimmed === "") return null;
  if (!NUMBER.test(trimmed)) return undefined;
  // "-0"은 0으로 둔다.
  const value = Number(trimmed.replaceAll(",", "")) + 0;
  return Number.isFinite(value) ? value : undefined;
}
