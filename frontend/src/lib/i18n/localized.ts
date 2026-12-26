/**
 * 한국어와 영어 문구를 묶는다. 값을 읽는 순간의 언어로 주므로, 묶음을 파일 맨 위에서 잡아 두어도 된다.
 * 글자 하나를 잡아 두면 그때의 언어로 굳으므로, 글자는 그릴 때 읽는다.
 */
import { currentLanguage } from "./language";

type Message = (...args: never[]) => string;

/** 한국어 문구와 같은 열쇠, 같은 함수 모양. 글자는 아무 글자나 된다. */
export type Shape<T> = T extends string
  ? string
  : T extends (...args: infer Args) => string
    ? (...args: Args) => string
    : { readonly [Key in keyof T]: Shape<T[Key]> };

const isGroup = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function pick(ko: unknown, en: unknown): unknown {
  return currentLanguage() === "en" ? en : ko;
}

function mirror(ko: Record<string, unknown>, en: Record<string, unknown>): Record<string, unknown> {
  const result = {};
  for (const [key, koValue] of Object.entries(ko)) {
    const enValue = en[key];
    let get: () => unknown;
    if (isGroup(koValue)) {
      const group = mirror(koValue, enValue as Record<string, unknown>);
      get = () => group;
    } else if (typeof koValue === "function") {
      // 함수는 부를 때의 언어를 고른다. 잡아 두고 나중에 불러도 그때의 언어로 만든다.
      const call = (...args: never[]): string => (pick(koValue, enValue) as Message)(...args);
      get = () => call;
    } else {
      get = () => pick(koValue, enValue);
    }
    Object.defineProperty(result, key, { enumerable: true, get });
  }
  return result as Record<string, unknown>;
}

export function localized<T extends object>(ko: T, en: Shape<T>): Shape<T> {
  return mirror(ko as Record<string, unknown>, en as unknown as Record<string, unknown>) as Shape<T>;
}
