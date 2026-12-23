import { vi } from "vitest";

type ChangeListener = (event: { matches: boolean }) => void;

export interface MatchMediaController {
  /** 화면 폭을 바꾸고, 결과가 달라진 쿼리의 구독자에게 알린다. */
  setWidth: (width: number) => void;
}

/** (min-width: Npx), (max-width: Npx), (prefers-reduced-motion: reduce)만 해석한다. */
function evaluate(query: string, width: number, reducedMotion: boolean): boolean {
  const min = /\(min-width:\s*(\d+(?:\.\d+)?)px\)/.exec(query);
  if (min) return width >= Number(min[1]);
  const max = /\(max-width:\s*(\d+(?:\.\d+)?)px\)/.exec(query);
  if (max) return width <= Number(max[1]);
  if (query.includes("prefers-reduced-motion")) return reducedMotion;
  return false;
}

/** jsdom에는 matchMedia가 없다. 화면 폭에 따라 결과가 바뀌는 가짜를 설치한다(시험이 끝나면 자동으로 걷는다). */
export function installMatchMedia(
  initialWidth: number,
  options: { reducedMotion?: boolean } = {},
): MatchMediaController {
  let width = initialWidth;
  const reducedMotion = options.reducedMotion ?? false;
  const subscribers = new Set<{ query: string; last: boolean; listener: ChangeListener }>();

  vi.stubGlobal("matchMedia", (query: string) => ({
    media: query,
    get matches() {
      return evaluate(query, width, reducedMotion);
    },
    addEventListener: (_type: string, listener: ChangeListener) => {
      subscribers.add({ query, last: evaluate(query, width, reducedMotion), listener });
    },
    removeEventListener: (_type: string, listener: ChangeListener) => {
      for (const subscriber of subscribers) {
        if (subscriber.listener === listener) subscribers.delete(subscriber);
      }
    },
  }));

  return {
    setWidth(next) {
      width = next;
      for (const subscriber of [...subscribers]) {
        const matches = evaluate(subscriber.query, width, reducedMotion);
        if (matches !== subscriber.last) {
          subscriber.last = matches;
          subscriber.listener({ matches });
        }
      }
    },
  };
}
