/** 과거 지도 타일을 지도에 넣는 그림. 켜져 있을 때만 등록하므로, 끄면 타일을 받지 않고 출처 표기도 사라진다. */
import type { Map as MapLibreMap, RasterSourceSpecification } from "maplibre-gl";
import type { HistoryMap } from "@/lib/api";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import type { ReleasableOverlay } from "@/lib/map/overlays";
import { pmtilesUrl } from "@/lib/map/pmtiles";

/** 소스와 레이어가 같은 id를 쓴다. `chigis-`로 시작해야 타일 실패를 배경지도의 것으로 세지 않는다. */
export const HISTORY_ID = `${LAYER_ID_PREFIX}history`;

const ENTITIES: Readonly<Record<string, string>> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

/** MapLibre는 출처 표기를 HTML로 넣는다. */
const escapeHtml = (value: string): string => value.replace(/[&<>"']/g, (mark) => ENTITIES[mark] ?? mark);

/** 그림을 그리는 데 쓰는 것. 위치 맞춤 화면의 시험판 타일처럼 다른 지도 파일도 넣을 수 있다. */
export type HistoryPicture = Pick<HistoryMap, "tiles" | "attribution">;

export function historySource(map: HistoryPicture, base: string = window.location.origin): RasterSourceSpecification {
  const { url, tile_size, min_zoom, max_zoom, bounds } = map.tiles;
  return {
    type: "raster",
    url: pmtilesUrl(url, base),
    tileSize: tile_size,
    minzoom: min_zoom,
    maxzoom: max_zoom,
    bounds: [...bounds],
    attribution: map.attribution.map(escapeHtml).join(", "),
  };
}

export class HistoryLayer implements ReleasableOverlay {
  private map: MapLibreMap | null = null;

  private current: HistoryPicture;

  constructor(
    info: HistoryPicture,
    private opacity: number,
    private readonly onTileError: (failed: boolean) => void,
  ) {
    this.current = info;
  }

  get info(): HistoryPicture {
    return this.current;
  }

  /** 타일은 그대로인 새 정보(언어를 바꿔 다시 받은 것): 소스를 다시 넣지 않고 출처 표기만 고친다. */
  update(info: HistoryPicture): void {
    this.current = info;
    const source = this.map?.getSource(HISTORY_ID) as { attribution?: string } | undefined;
    const { attribution } = historySource(info);
    if (!this.map || !source || source.attribution === attribution) return;
    source.attribution = attribution;
    this.map.fire("styledata", { dataType: "style" });
  }

  attach(map: MapLibreMap, beforeId: string | undefined): void {
    this.release();
    this.map = map;
    map.on("error", this.handleError);
    this.onTileError(false);
    if (!map.getSource(HISTORY_ID)) map.addSource(HISTORY_ID, historySource(this.current));
    if (!map.getLayer(HISTORY_ID)) {
      map.addLayer(
        { id: HISTORY_ID, type: "raster", source: HISTORY_ID, paint: { "raster-opacity": this.opacity } },
        beforeId,
      );
    }
  }

  setOpacity(opacity: number): void {
    this.opacity = opacity;
    if (this.map?.getLayer(HISTORY_ID)) this.map.setPaintProperty(HISTORY_ID, "raster-opacity", opacity);
  }

  /** 스타일이 바뀌거나 지도가 사라진다. 다시 붙기 전까지 지도를 건드리지 않는다. */
  release(): void {
    this.map?.off("error", this.handleError);
    this.map = null;
  }

  detach(map: MapLibreMap): void {
    this.release();
    // 배경지도를 바꾸는 중이면 이미 지워졌을 수 있어 있는 것만 지운다.
    if (map.getLayer(HISTORY_ID)) map.removeLayer(HISTORY_ID);
    if (map.getSource(HISTORY_ID)) map.removeSource(HISTORY_ID);
  }

  private readonly handleError = (event: object): void => {
    if ((event as { sourceId?: unknown }).sourceId === HISTORY_ID) this.onTileError(true);
  };
}
