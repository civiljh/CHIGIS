/** 지도 화면이 쓰는 사전: 영어에 한글이 없고, 같은 값을 넣으면 두 언어에 같은 수가 나온다. */
import { describe, expect, it } from "vitest";
import { uiEn } from "@/components/ui/messages.en";
import { uiKo } from "@/components/ui/messages.ko";
import { addressEn } from "@/lib/address/messages.en";
import { addressKo } from "@/lib/address/messages.ko";
import { apiEn } from "@/lib/api/messages.en";
import { apiKo } from "@/lib/api/messages.ko";
import { evidenceEn } from "@/lib/cell-evidence/messages.en";
import { evidenceKo } from "@/lib/cell-evidence/messages.ko";
import { historyEn } from "@/lib/histmap/messages.en";
import { historyKo } from "@/lib/histmap/messages.ko";
import { infoEn } from "@/lib/info/messages.en";
import { infoKo } from "@/lib/info/messages.ko";
import { messagesEn } from "@/lib/messages.en";
import { messagesKo } from "@/lib/messages.ko";

const HANGUL = /[가-힣ㄱ-ㅎㅏ-ㅣ]/;
type Message = (...args: unknown[]) => string;

/** 영어 문장에 일부러 넣은 한국어 보기(‘…’ 안). 화면은 `mixedText`로 `lang="ko"`를 붙인다. */
const KOREAN_EXAMPLES = new Set(["address.picker.none"]);

/** 1,100과 1100, 05와 5, −1과 -1을 같게 본다. 3D는 수가 아니라 말이다. */
const numbersIn = (text: string): number[] =>
  (text.replace(/−/g, "-").replace(/\b3D\b/g, "").match(/-?\d+(?:,\d{3})*(?:\.\d+)?/g) ?? [])
    .map((found) => Math.abs(Number(found.replace(/,/g, ""))))
    .sort((a, b) => a - b);

/** 인자마다 다른 수를 넣는다. 목록을 받는 함수는 목록으로 부른다. */
function call(message: Message): string {
  const args = Array.from({ length: message.length }, (_, index) => String(11 * (index + 2)));
  try {
    return message(...args);
  } catch {
    return message(...args.map((arg) => [arg]));
  }
}

function pairs(ko: unknown, en: unknown, path: string): [string, string, string][] {
  if (typeof ko === "string") return [[path, ko, en as string]];
  if (typeof ko === "function") return [[path, call(ko as Message), call(en as Message)]];
  return Object.entries(ko as object).flatMap(([key, value]) =>
    pairs(value, (en as Record<string, unknown>)[key], `${path}.${key}`),
  );
}

const DICTIONARIES = {
  messages: [messagesKo, messagesEn],
  evidence: [evidenceKo, evidenceEn],
  info: [infoKo, infoEn],
  history: [historyKo, historyEn],
  address: [addressKo, addressEn],
  api: [apiKo, apiEn],
  ui: [uiKo, uiEn],
} as const;

describe.each(Object.entries(DICTIONARIES))("%s 영어 사전", (name, [ko, en]) => {
  const all = pairs(ko, en, name);

  it("같은 열쇠가 모두 있고 영어에 한글이 없다", () => {
    for (const [path, , english] of all) {
      expect(typeof english, path).toBe("string");
      const checked = KOREAN_EXAMPLES.has(path) ? english.replace(/‘[^’]*’/g, "") : english;
      expect(checked, path).not.toMatch(HANGUL);
    }
  });

  it("같은 값을 넣으면 같은 수가 나온다", () => {
    for (const [path, korean, english] of all) {
      expect(numbersIn(english), `${path}: ${korean} / ${english}`).toEqual(numbersIn(korean));
    }
  });
});
