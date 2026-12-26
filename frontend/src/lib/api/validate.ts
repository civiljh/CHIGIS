/** 응답의 형식을 확인하는 작은 도구. 값을 바꾸지 않고 그대로 돌려준다. */
import type { Level } from "./types";

/** 문서와 다른 항목의 위치(예: `types[2].components[0].factors[1].value`). 값은 담지 않는다. */
export class FormatError extends Error {
  constructor(readonly path: string) {
    super(`응답 형식 오류: ${path}`);
  }
}

export type Check<T> = (value: unknown, path: string) => T;

type Shape = Record<string, Check<unknown>>;
type Checked<S extends Shape> = { [K in keyof S]: ReturnType<S[K]> };

export function fail(path: string): never {
  throw new FormatError(path || "body");
}

export const text: Check<string> = (value, path) => (typeof value === "string" ? value : fail(path));

export const flag: Check<boolean> = (value, path) => (typeof value === "boolean" ? value : fail(path));

export const num: Check<number> = (value, path) =>
  typeof value === "number" && Number.isFinite(value) ? value : fail(path);

export const anything: Check<unknown> = (value) => value;

/** 0–100 점수 */
export const score: Check<number> = (value, path) => {
  const number = num(value, path);
  return number >= 0 && number <= 100 ? number : fail(path);
};

export const level: Check<Level> = (value, path) =>
  value === 1 || value === 2 || value === 3 || value === 4 || value === 5 ? value : fail(path);

/** 날짜나 일시. 화면에서 날짜로 바꿀 수 없는 값은 받지 않는다. */
export const dateText: Check<string> = (value, path) => {
  const written = text(value, path);
  return Number.isNaN(Date.parse(written)) ? fail(path) : written;
};

export function oneOf<const T extends string>(...values: readonly T[]): Check<T> {
  return (value, path) => (values.includes(value as T) ? (value as T) : fail(path));
}

/** 없을 수 있는 항목. 있으면 `check`로 확인한다. */
export function optional<T>(check: Check<T>): Check<T | undefined> {
  return (value, path) => (value === undefined ? undefined : check(value, path));
}

export function nullable<T>(check: Check<T>): Check<T | null> {
  return (value, path) => (value === null ? null : check(value, path));
}

/** 적은 항목을 모두 확인한다. 빠진 항목은 `undefined`라서 걸리고, 더 있는 항목은 그대로 둔다. */
export function object<S extends Shape>(shape: S): Check<Checked<S>> {
  return (value, path) => {
    if (typeof value !== "object" || value === null || Array.isArray(value)) fail(path);
    const record = value as Record<string, unknown>;
    for (const [key, check] of Object.entries(shape)) check(record[key], path ? `${path}.${key}` : key);
    return value as Checked<S>;
  };
}

export function list<T>(check: Check<T>): Check<readonly T[]> {
  return (value, path) => {
    if (!Array.isArray(value)) fail(path);
    value.forEach((item, index) => check(item, `${path}[${index}]`));
    return value as readonly T[];
  };
}

/** 개수가 정해진 목록 */
export function sized<T>(count: number, check: Check<T>): Check<readonly T[]> {
  const items = list(check);
  return (value, path) => {
    const result = items(value, path);
    return result.length === count ? result : fail(path);
  };
}

/** `keys`가 하나씩 모두 있는 목록. 순서는 보지 않는다. */
export function oneEach<T extends { key: string }>(keys: readonly string[], check: Check<T>): Check<readonly T[]> {
  const items = sized(keys.length, check);
  return (value, path) => {
    const result = items(value, path);
    const found = new Set(result.map((item) => item.key));
    return keys.every((key) => found.has(key)) ? result : fail(path);
  };
}

/** 등급 1–5가 순서대로 하나씩 */
export function fiveLevels<T extends { level: Level }>(check: Check<T>): Check<readonly T[]> {
  const items = sized(5, check);
  return (value, path) => {
    const result = items(value, path);
    result.forEach((item, index) => {
      if (item.level !== index + 1) fail(`${path}[${index}].level`);
    });
    return result;
  };
}
