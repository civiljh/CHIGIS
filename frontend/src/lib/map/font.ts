import { MAP_FONT_FAMILY } from "@/lib/map/config";

const FIRST_HANGUL_SYLLABLE = 0xac00;
const LAST_HANGUL_SYLLABLE = 0xd7a3;

/**
 * 한글 완성형 11,172자. 글꼴이 unicode-range 조각으로 나뉘어 있어서, 글자를 그리기 전에
 * 필요한 조각을 모두 받아 두려고 쓴다. 한글은 84조각(약 1MB, 한 번 받으면 캐시된다)이며
 * 자주 쓰는 글자만 골라도 조각 수가 줄지 않는다.
 */
export const HANGUL_SYLLABLES = Array.from(
  { length: LAST_HANGUL_SYLLABLE - FIRST_HANGUL_SYLLABLE + 1 },
  (_, index) => String.fromCharCode(FIRST_HANGUL_SYLLABLE + index),
).join("");

export interface WarmUpOptions {
  fonts?: Pick<FontFaceSet, "load"> | undefined;
  timeoutMs?: number;
}

export const FONT_WARM_UP_TIMEOUT_MS = 3000;

/**
 * 지도 지명에 쓸 한글 조각을 미리 받는다. MapLibre는 지명 글자를 한 번 그리면 다시 그리지
 * 않으므로, 글꼴이 늦게 도착하면 일부 글자만 시스템 글꼴로 남는다. 받지 못해도 지도는 계속 만든다.
 * @returns 글꼴을 모두 받았으면 true, 시간이 지났거나 실패했으면 false
 */
export async function warmUpMapFont(options: WarmUpOptions = {}): Promise<boolean> {
  const { timeoutMs = FONT_WARM_UP_TIMEOUT_MS } = options;
  const fonts = "fonts" in options ? options.fonts : document.fonts;
  if (!fonts || typeof fonts.load !== "function") return false;

  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<boolean>((resolve) => {
    timer = setTimeout(() => resolve(false), timeoutMs);
  });
  const load = fonts.load(`400 48px ${MAP_FONT_FAMILY}`, HANGUL_SYLLABLES).then(
    () => true,
    () => false,
  );
  try {
    return await Promise.race([load, timeout]);
  } finally {
    clearTimeout(timer);
  }
}
