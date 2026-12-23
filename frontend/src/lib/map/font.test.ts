import { afterEach, describe, expect, it, vi } from "vitest";
import { FONT_WARM_UP_TIMEOUT_MS, HANGUL_SYLLABLES, warmUpMapFont } from "@/lib/map/font";

describe("HANGUL_SYLLABLES", () => {
  it("한글 완성형 11,172자를 빠짐없이 담는다", () => {
    expect(HANGUL_SYLLABLES).toHaveLength(11172);
    expect(new Set(HANGUL_SYLLABLES).size).toBe(11172);
    expect(HANGUL_SYLLABLES.startsWith("가")).toBe(true);
    expect(HANGUL_SYLLABLES.endsWith("힣")).toBe(true);
  });

  it("경주시 지명에 쓰는 글자가 들어 있다", () => {
    for (const syllable of "경주시불국사석굴암첨성대") {
      expect(HANGUL_SYLLABLES).toContain(syllable);
    }
  });
});

describe("warmUpMapFont", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("IBM Plex Sans KR 400 글꼴과 한글 전체를 요청한다", async () => {
    const load = vi.fn(async () => []);

    await expect(warmUpMapFont({ fonts: { load } })).resolves.toBe(true);

    expect(load).toHaveBeenCalledWith('400 48px "IBM Plex Sans KR"', HANGUL_SYLLABLES);
  });

  it("글꼴을 받지 못해도 예외를 던지지 않고 false를 돌려준다", async () => {
    const load = vi.fn(async () => {
      throw new Error("network");
    });

    await expect(warmUpMapFont({ fonts: { load } })).resolves.toBe(false);
  });

  it("제한 시간(기본 3초)이 지나면 기다리지 않고 false를 돌려준다", async () => {
    vi.useFakeTimers();
    expect(FONT_WARM_UP_TIMEOUT_MS).toBe(3000);
    const load = vi.fn(() => new Promise<FontFace[]>(() => undefined));
    const outcome = warmUpMapFont({ fonts: { load } });

    await vi.advanceTimersByTimeAsync(FONT_WARM_UP_TIMEOUT_MS);

    await expect(outcome).resolves.toBe(false);
  });

  it("끝나면 타이머를 남기지 않는다", async () => {
    vi.useFakeTimers();
    const load = vi.fn(async () => []);

    await warmUpMapFont({ fonts: { load } });

    expect(vi.getTimerCount()).toBe(0);
  });

  it("글꼴 API가 없는 환경에서는 false", async () => {
    await expect(warmUpMapFont({ fonts: undefined })).resolves.toBe(false);
  });
});
