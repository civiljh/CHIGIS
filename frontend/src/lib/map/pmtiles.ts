/** 지도 타일 묶음(PMTiles)을 범위 요청으로 읽게 한다. */
import type * as MapLibre from "maplibre-gl";
import type { AddProtocolAction } from "maplibre-gl";
import { Protocol } from "pmtiles";
import { isAbortError } from "@/lib/api";

const SCHEME = "pmtiles";
const TILE_REQUEST = /^pmtiles:\/\/(.+)\/\d+\/\d+\/\d+$/;

/** 지도 파일 주소는 분석 정보가 준 그대로 쓰고, 상대 주소에는 화면의 주소만 붙인다. */
export function pmtilesUrl(url: string, base: string = window.location.origin): string {
  return `${SCHEME}://${new URL(url, base).href}`;
}

function archiveOf(requestUrl: string): string {
  return TILE_REQUEST.exec(requestUrl)?.[1] ?? requestUrl.slice(`${SCHEME}://`.length);
}

/**
 * pmtiles는 실패한 파일 정보 요청까지 기억해, 서버가 잠깐 끊긴 뒤에도 계속 실패한다.
 * 취소가 아닌 실패가 나면 그 파일의 객체를 버려 다음 요청이 다시 읽게 한다.
 */
export function createPmtilesHandler(protocol: Protocol = new Protocol()): AddProtocolAction {
  type Response = Awaited<ReturnType<AddProtocolAction>>;
  return async (request, abortController) => {
    try {
      // pmtiles의 형식은 타일 정보(JSON)의 data를 unknown으로 둔다.
      return (await protocol.tilev4(request, abortController)) as Response;
    } catch (error) {
      if (!isAbortError(error)) protocol.tiles.delete(archiveOf(request.url));
      throw error;
    }
  };
}

const registered = new WeakSet<object>();

export function registerPmtiles(maplibre: Pick<typeof MapLibre, "addProtocol">): void {
  if (registered.has(maplibre)) return;
  registered.add(maplibre);
  maplibre.addProtocol(SCHEME, createPmtilesHandler());
}
