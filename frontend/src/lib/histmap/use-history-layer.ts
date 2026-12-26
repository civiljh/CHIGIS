import { useEffect } from "react";
import { registerBackdropOverlay } from "@/lib/map/overlays";
import { HistoryLayer } from "./layer";
import { useHistoryStore, type HistoryState } from "./store";

/** 과거 지도를 켰을 때만 지도에 등록하고, 저장소가 바뀌면 고친다. React는 다시 그리지 않는다. */
export function useHistoryLayer(): void {
  useEffect(() => {
    let layer: HistoryLayer | null = null;
    let unregister: (() => void) | null = null;
    const remove = (): void => {
      unregister?.();
      unregister = null;
      layer = null;
    };
    const sync = (state: HistoryState, previous: HistoryState): void => {
      const info = state.shown && state.load.status === "ready" ? state.load.map : null;
      if (!info) return remove();
      // 타일을 다시 받을 때는 레이어와 소스를 지웠다가 다시 넣는다.
      if (!layer || layer.info.tiles.url !== info.tiles.url || state.tileRetry !== previous.tileRetry) {
        remove();
        layer = new HistoryLayer(info, state.opacity, state.setTileFailed);
        unregister = registerBackdropOverlay(layer);
        return;
      }
      if (layer.info !== info) layer.update(info);
      if (state.opacity !== previous.opacity) layer.setOpacity(state.opacity);
    };
    const initial = useHistoryStore.getState();
    sync(initial, initial);
    const unsubscribe = useHistoryStore.subscribe(sync);
    return () => {
      unsubscribe();
      remove();
    };
  }, []);
}
