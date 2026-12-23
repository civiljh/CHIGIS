import { resolveBasemapStyleUrl } from "@/lib/map/basemap-style";

type Bounds = [[number, number], [number, number]];

/** 처음 보여 줄 범위: [서쪽 경도, 남쪽 위도], [동쪽 경도, 북쪽 위도]. 경주시 전체(시 경계의 동쪽 끝은 129.555°). */
export const STUDY_AREA_BOUNDS: Bounds = [
  [128.97, 35.63],
  [129.56, 36.08],
];

/** 이동 한계. 경주시 주변만 둘러볼 수 있다. */
export const MAX_BOUNDS: Bounds = [
  [127.9, 34.9],
  [130.6, 36.8],
];

export const MIN_ZOOM = 7;
export const MAX_ZOOM = 18;

/** 빌드할 때 정해진다. 비어 있으면 OpenFreeMap Positron. */
export const BASEMAP_STYLE_URL = resolveBasemapStyleUrl(
  process.env.NEXT_PUBLIC_BASEMAP_STYLE_URL,
);

/** 한국어 지명 글꼴. 패키지(@fontsource)에서 직접 제공하며 외부 글꼴 서버를 쓰지 않는다. */
export const MAP_FONT_FAMILY = '"IBM Plex Sans KR"';
