import { useEffect } from "react";
import { AnalysisLayers } from "@/lib/map/analysis-layers";
import type { LayerState } from "@/lib/map/layer-specs";
import { registerBaseOverlay } from "@/lib/map/overlays";
import { useMapStore, type MapState } from "@/lib/store";

export function layerStateOf(state: MapState): LayerState {
  return {
    meta: state.metaState.status === "ready" ? state.metaState.meta : null,
    view: { kind: state.viewKind, heritageType: state.heritageType },
    scale: state.scale,
    opacity: state.opacity,
    references: state.references,
    selection: state.selection.status === "ready" ? state.selection.cell.polygon : null,
  };
}

const LAYER_KEYS = ["metaState", "viewKind", "heritageType", "scale", "opacity", "references", "selection"] as const;

/** 분석 결과와 참고 레이어를 지도에 등록하고 저장소가 바뀌면 고친다. React는 다시 그리지 않는다. */
export function useAnalysisLayers(): void {
  useEffect(() => {
    const { setHover, setTileError, setPatternError } = useMapStore.getState();
    const layers = new AnalysisLayers(layerStateOf(useMapStore.getState()), {
      onHover: setHover,
      onTileError: setTileError,
      onPatternError: setPatternError,
    });
    let unregister = registerBaseOverlay(layers);
    const unsubscribe = useMapStore.subscribe((state, previous) => {
      if (LAYER_KEYS.some((key) => state[key] !== previous[key])) layers.setState(layerStateOf(state));
      if (state.tileRetry !== previous.tileRetry) {
        // 레이어와 소스를 지웠다가 다시 넣어 지도 파일을 다시 받는다.
        unregister();
        unregister = registerBaseOverlay(layers);
      }
    });
    return () => {
      unsubscribe();
      unregister();
    };
  }, []);
}
