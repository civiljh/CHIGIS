/** 구역 시험에서 함께 쓰는 값. 시험 파일에서만 가져다 쓴다. 좌표는 지어낸 것이다. */
import type { PolygonGeometry } from "@/lib/api";
import type { ZoneStorage } from "./storage";

export const SQUARE: PolygonGeometry = {
  type: "Polygon",
  coordinates: [
    [
      [129.3, 35.9],
      [129.303, 35.9],
      [129.303, 35.902],
      [129.3, 35.902],
      [129.3, 35.9],
    ],
  ],
};

export const OTHER_SQUARE: PolygonGeometry = {
  type: "Polygon",
  coordinates: [
    [
      [129.31, 35.91],
      [129.312, 35.91],
      [129.312, 35.912],
      [129.31, 35.912],
      [129.31, 35.91],
    ],
  ],
};

export function memoryStorage(initial: string | null = null): ZoneStorage & { value: () => string | null } {
  let stored = initial;
  return {
    getItem: () => stored,
    setItem: (_, value) => {
      stored = value;
    },
    value: () => stored,
  };
}

/** 원하는 때에 끝낼 수 있는 약속 */
export function deferred<T>(): {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (reason: unknown) => void;
} {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((done, fail) => {
    resolve = done;
    reject = fail;
  });
  return { promise, resolve, reject };
}
