import { afterEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_BASEMAP_STYLE_URL } from "@/lib/map/basemap-style";
import { MAX_BOUNDS, MAX_ZOOM, MIN_ZOOM, STUDY_AREA_BOUNDS } from "@/lib/map/config";

/** 환경변수는 모듈을 불러올 때 한 번 읽히므로, 값을 바꿀 때마다 모듈을 새로 불러온다. */
async function loadStyleUrl(envValue: string | undefined): Promise<string> {
  vi.resetModules();
  if (envValue === undefined) vi.stubEnv("NEXT_PUBLIC_BASEMAP_STYLE_URL", undefined);
  else vi.stubEnv("NEXT_PUBLIC_BASEMAP_STYLE_URL", envValue);
  const config = await import("@/lib/map/config");
  return config.BASEMAP_STYLE_URL;
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("지도 설정", () => {
  it("처음 범위는 경도 128.97–129.56, 위도 35.63–36.08이다", () => {
    expect(STUDY_AREA_BOUNDS).toEqual([
      [128.97, 35.63],
      [129.56, 36.08],
    ]);
  });

  it("이동 한계는 경도 127.9–130.6, 위도 34.9–36.8이다", () => {
    expect(MAX_BOUNDS).toEqual([
      [127.9, 34.9],
      [130.6, 36.8],
    ]);
  });

  it("처음 범위가 이동 한계 안에 있다", () => {
    const [[west, south], [east, north]] = STUDY_AREA_BOUNDS;
    const [[maxWest, maxSouth], [maxEast, maxNorth]] = MAX_BOUNDS;
    expect(west).toBeGreaterThan(maxWest);
    expect(south).toBeGreaterThan(maxSouth);
    expect(east).toBeLessThan(maxEast);
    expect(north).toBeLessThan(maxNorth);
    expect(west).toBeLessThan(east);
    expect(south).toBeLessThan(north);
  });

  it("줌은 7에서 18까지다", () => {
    expect(MIN_ZOOM).toBe(7);
    expect(MAX_ZOOM).toBe(18);
  });

  it("환경변수가 없거나 비어 있으면 기본 스타일 주소를 쓴다", async () => {
    expect(await loadStyleUrl(undefined)).toBe(DEFAULT_BASEMAP_STYLE_URL);
    expect(await loadStyleUrl("")).toBe(DEFAULT_BASEMAP_STYLE_URL);
    expect(await loadStyleUrl("   ")).toBe(DEFAULT_BASEMAP_STYLE_URL);
  });

  it("환경변수로 배경지도 스타일 주소를 바꿀 수 있다", async () => {
    expect(await loadStyleUrl("https://styles.example.test/custom.json")).toBe(
      "https://styles.example.test/custom.json",
    );
  });
});
