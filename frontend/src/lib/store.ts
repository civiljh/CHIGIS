import { create } from "zustand";
import type { AnalysisViewKind, ColorScale } from "@/lib/analysis-view";
import type { Bounds, CellDetail, HeritageTypeKey, LonLat, Meta } from "@/lib/api";
import type { LngLat } from "@/lib/coords";
import type { HoverInfo } from "@/lib/map/analysis-layers";
import { DEFAULT_OPACITY, type ReferenceVisibility } from "@/lib/map/layer-specs";
import {
  closePanel,
  initialPanelState,
  openPanel,
  togglePanel,
  type PanelId,
  type PanelState,
} from "@/lib/panels";

export type BasemapChoice = "standard" | "none";
/** loading: 지도를 준비하는 중, ready: 선택한 배경으로 표시 중, fallback: 배경지도를 쓸 수 없어 단색 배경으로 표시 중 */
export type MapPhase = "loading" | "ready" | "fallback";

export interface MapViewport extends LngLat {
  zoom: number;
}

/** 분석 정보(`GET /api/v1/meta`). not_ready: 서버에 분석 결과가 아직 없음 */
export type MetaState =
  | { status: "loading" }
  | { status: "ready"; meta: Meta }
  | { status: "error"; kind: "not_ready" | "network" | "format" | "server"; message: string };

/** 선택한 격자. notice: 수면·경계 밖처럼 분석하지 않은 곳 */
export type SelectionState =
  | { status: "none" }
  | { status: "loading"; target: LonLat | string }
  | { status: "ready"; target: LonLat | string; cell: CellDetail }
  | { status: "notice"; target: LonLat | string; message: string }
  | { status: "error"; target: LonLat | string; message: string };

/** 지도를 옮겨 달라는 부탁. 같은 범위를 다시 부탁해도 알아채도록 번호를 붙인다. */
export interface BoundsRequest {
  id: number;
  bounds: Bounds;
}

export interface MapState {
  basemap: BasemapChoice;
  phase: MapPhase;
  /** 배경지도 재시도 요청이 진행 중인지 */
  retrying: boolean;
  /** 직전 "다시 시도"가 연결에 실패했는지. 새로 시도하면 false로 돌아간다. */
  retryFailed: boolean;
  /** 지도를 아예 표시하지 못한 경우의 원인(WebGL 등) */
  fatalError: string | null;
  /** 마우스가 지도 위에 있을 때의 좌표. 밖이면 null */
  pointer: LngLat | null;
  /** 지도 중심과 줌. 지도가 만들어지기 전에는 null */
  viewport: MapViewport | null;
  /** 값이 바뀔 때마다 지도가 경주시 전체로 이동한다 */
  fitRequest: number;
  /** 끄면 지도 클릭, Enter, 가운데 십자 표시, 선택을 푸는 Esc가 동작하지 않는다 */
  cellSelectionEnabled: boolean;
  boundsRequest: BoundsRequest | null;
  metaState: MetaState;
  viewKind: AnalysisViewKind;
  heritageType: HeritageTypeKey;
  scale: ColorScale;
  opacity: number;
  references: ReferenceVisibility;
  /** 마우스 아래 격자의 값 */
  hover: HoverInfo | null;
  /** 지도 파일의 일부를 받지 못했는지 */
  tileError: boolean;
  /** 값이 바뀔 때마다 지도 파일을 다시 받는다 */
  tileRetry: number;
  /** 점무늬나 빗금을 지도에 넣지 못했는지 */
  patternError: boolean;
  selection: SelectionState;
  panels: PanelState;
  setBasemap: (basemap: BasemapChoice) => void;
  setPhase: (phase: MapPhase) => void;
  setRetrying: (retrying: boolean) => void;
  setRetryFailed: (retryFailed: boolean) => void;
  setFatalError: (message: string | null) => void;
  setPointer: (pointer: LngLat | null) => void;
  setViewport: (viewport: MapViewport | null) => void;
  requestFit: () => void;
  setCellSelectionEnabled: (enabled: boolean) => void;
  /** 지도를 그 범위로 옮긴다(가장 크게 확대해도 줌 16) */
  requestBounds: (bounds: Bounds) => void;
  setViewKind: (viewKind: AnalysisViewKind) => void;
  setHeritageType: (heritageType: HeritageTypeKey) => void;
  setScale: (scale: ColorScale) => void;
  setOpacity: (opacity: number) => void;
  setReference: (key: keyof ReferenceVisibility, visible: boolean) => void;
  setHover: (hover: HoverInfo | null) => void;
  setTileError: (tileError: boolean) => void;
  setPatternError: (patternError: boolean) => void;
  retryTiles: () => void;
  openPanel: (id: PanelId, docked: boolean) => void;
  togglePanel: (id: PanelId, docked: boolean) => void;
  closePanel: (id: PanelId) => void;
}

export const initialMapState = {
  basemap: "standard",
  phase: "loading",
  retrying: false,
  retryFailed: false,
  fatalError: null,
  pointer: null,
  viewport: null,
  fitRequest: 0,
  cellSelectionEnabled: true,
  boundsRequest: null,
  metaState: { status: "loading" },
  viewKind: "risk",
  heritageType: "tomb",
  scale: "classes",
  opacity: DEFAULT_OPACITY,
  references: { designated: true, protection: false, waterways: true, boundary: true },
  hover: null,
  tileError: false,
  tileRetry: 0,
  patternError: false,
  selection: { status: "none" },
  panels: initialPanelState,
} satisfies Partial<MapState>;

export const useMapStore = create<MapState>()((set) => ({
  ...initialMapState,
  setBasemap: (basemap) => set({ basemap }),
  setPhase: (phase) => set({ phase }),
  setRetrying: (retrying) => set(retrying ? { retrying, retryFailed: false } : { retrying }),
  setRetryFailed: (retryFailed) => set({ retryFailed }),
  setFatalError: (fatalError) => set({ fatalError }),
  setPointer: (pointer) => set({ pointer }),
  setViewport: (viewport) => set({ viewport }),
  requestFit: () => set((state) => ({ fitRequest: state.fitRequest + 1 })),
  setCellSelectionEnabled: (cellSelectionEnabled) => set({ cellSelectionEnabled }),
  requestBounds: (bounds) =>
    set((state) => ({ boundsRequest: { bounds, id: (state.boundsRequest?.id ?? 0) + 1 } })),
  setViewKind: (viewKind) => set({ viewKind }),
  setHeritageType: (heritageType) => set({ heritageType }),
  setScale: (scale) => set({ scale }),
  setOpacity: (opacity) => set({ opacity: Math.min(1, Math.max(0, opacity)) }),
  setReference: (key, visible) => set((state) => ({ references: { ...state.references, [key]: visible } })),
  setHover: (hover) => set({ hover }),
  setTileError: (tileError) => set({ tileError }),
  setPatternError: (patternError) => set({ patternError }),
  retryTiles: () => set((state) => ({ tileError: false, tileRetry: state.tileRetry + 1 })),
  openPanel: (id, docked) => set((state) => ({ panels: openPanel(state.panels, id, docked) })),
  togglePanel: (id, docked) => set((state) => ({ panels: togglePanel(state.panels, id, docked) })),
  closePanel: (id) => set((state) => ({ panels: closePanel(state.panels, id) })),
}));
