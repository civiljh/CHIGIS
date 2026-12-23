/** 지도 레이어 시험에 쓰는 상태. 분석 정보는 공통 시험 자료를 쓴다. */
import type { LayerState } from "@/lib/map/layer-specs";

export function layerState(overrides: Partial<LayerState> = {}): LayerState {
  return {
    meta: null,
    view: { kind: "risk", heritageType: "tomb" },
    scale: "classes",
    opacity: 0.72,
    references: { designated: true, protection: false, waterways: true, boundary: true },
    selection: null,
    ...overrides,
  };
}
