/** 과거 지도 정보 `GET /api/v1/history-map` (docs/API.md 9장). 보기 전용이며 분석에는 쓰지 않는다. */
import { request, type RequestOptions } from "./client";
import { dateText, fail, flag, list, nullable, num, object, sized, text, type Check } from "./validate";

export interface HistoryTiles {
  /** PMTiles 주소. 이 서버 안의 경로다. */
  url: string;
  min_zoom: number;
  max_zoom: number;
  tile_size: number;
  bounds: readonly [west: number, south: number, east: number, north: number];
}

export interface HistorySheet {
  id: string;
  name: string;
  name_ko: string;
  surveyed: number;
  revised: number;
  source_url: string;
}

export interface HistoryMap {
  title: string;
  tiles: HistoryTiles;
  sheets: readonly HistorySheet[];
  position_check: { points: number; median_m: number; max_m: number };
  /** 분석한 육지 격자 가운데 지도가 그려진 비율(%) */
  land_covered_percent: number;
  attribution: readonly string[];
  license: string;
  retrieved_at: string;
  notes: readonly string[];
}

export interface HistoryMapResponse {
  available: boolean;
  map: HistoryMap | null;
}

/** 지도 파일은 이 서버에서만 받는다. 다른 곳의 주소는 받지 않는다. */
const sitePath: Check<string> = (value, path) => {
  const written = text(value, path);
  return written.startsWith("/") && !written.startsWith("//") ? written : fail(path);
};

/** 링크로 여는 주소. `javascript:` 같은 것은 받지 않는다. */
const webUrl: Check<string> = (value, path) => {
  const written = text(value, path);
  return /^https?:\/\//.test(written) ? written : fail(path);
};

const sheet = object({ id: text, name: text, name_ko: text, surveyed: num, revised: num, source_url: webUrl });

const sheets: Check<readonly HistorySheet[]> = (value, path) => {
  const items = list(sheet)(value, path);
  return items.length > 0 ? items : fail(path);
};

const historyMap = object({
  title: text,
  tiles: object({ url: sitePath, min_zoom: num, max_zoom: num, tile_size: num, bounds: sized(4, num) }),
  sheets,
  position_check: object({ points: num, median_m: num, max_m: num }),
  land_covered_percent: num,
  attribution: list(text),
  license: text,
  retrieved_at: dateText,
  notes: list(text),
});

const response = object({ available: flag, map: nullable(historyMap) });

const checkHistoryMap: Check<HistoryMapResponse> = (value, path) => {
  const { available, map } = response(value, path);
  // `available`과 `map`은 함께 있거나 함께 없다.
  if (available !== (map !== null)) fail(path ? `${path}.map` : "map");
  return value as HistoryMapResponse;
};

const NONE: HistoryMapResponse = { available: false, map: null };

export function getHistoryMap(options?: RequestOptions): Promise<HistoryMapResponse> {
  return request(
    { url: "/api/v1/history-map", check: checkHistoryMap, timeoutMs: 20_000, whenMissing: NONE },
    options,
  );
}
