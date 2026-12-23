/** info: 안내, cell: 선택한 격자, zone: 개발 구역. 셋은 오른쪽의 같은 자리를 쓴다. */
export type PanelId = "layers" | "info" | "cell" | "zone";

/**
 * 패널을 사용자가 직접 여닫았는지와 마지막으로 연 패널.
 * null은 "아직 건드리지 않음"이며 화면 폭에 따른 기본값을 따른다.
 */
export interface PanelState {
  layers: boolean | null;
  info: boolean | null;
  cell: boolean | null;
  zone: boolean | null;
  lastOpened: PanelId | null;
}

export const initialPanelState: PanelState = { layers: null, info: null, cell: null, zone: null, lastOpened: null };

export type OpenPanels = Record<PanelId, boolean>;

/** 좁은 화면에서 Esc로 닫는 차례 */
const PANELS: readonly PanelId[] = ["cell", "zone", "layers", "info"];
const RIGHT_PANELS: readonly PanelId[] = ["cell", "zone", "info"];

/** 같은 자리를 쓰는 패널: 넓은 화면에서는 오른쪽 패널끼리, 좁은 화면에서는 모두 */
function sharing(id: PanelId, docked: boolean): readonly PanelId[] {
  if (!docked) return PANELS.filter((other) => other !== id);
  return RIGHT_PANELS.includes(id) ? RIGHT_PANELS.filter((other) => other !== id) : [];
}

/**
 * 지금 열려 있는 패널.
 * docked(1024px 이상)에서는 레이어 패널만 기본으로 열려 있고 오른쪽 패널 하나를 함께 열 수 있다.
 * 겹쳐 열리는 좁은 화면에서는 모두 닫혀 있고 한 번에 하나만 열린다.
 */
export function resolveOpen(state: PanelState, docked: boolean): OpenPanels {
  const open: OpenPanels = {
    layers: state.layers ?? docked,
    info: state.info ?? false,
    cell: state.cell ?? false,
    zone: state.zone ?? false,
  };
  // 넓은 화면에서 연 것이 좁아진 화면에 남은 경우처럼 자리가 겹치면, 나중에 연 쪽만 남긴다.
  const priority = state.lastOpened ? [state.lastOpened, ...PANELS] : PANELS;
  for (const id of priority) {
    if (open[id]) for (const other of sharing(id, docked)) open[other] = false;
  }
  return open;
}

export function openPanel(state: PanelState, id: PanelId, docked: boolean): PanelState {
  const next: PanelState = { ...state, [id]: true, lastOpened: id };
  for (const other of sharing(id, docked)) next[other] = false;
  return next;
}

export function togglePanel(state: PanelState, id: PanelId, docked: boolean): PanelState {
  return resolveOpen(state, docked)[id] ? closePanel(state, id) : openPanel(state, id, docked);
}

export function closePanel(state: PanelState, id: PanelId): PanelState {
  return { ...state, [id]: false };
}

/** 좁은 화면에서 Esc가 닫을 패널. 겹쳐 열린 패널이 없으면 null */
export function topOverlay(state: PanelState, docked: boolean): PanelId | null {
  if (docked) return null;
  const open = resolveOpen(state, docked);
  return PANELS.find((id) => open[id]) ?? null;
}

export function isPanelId(value: string | undefined): value is PanelId {
  return PANELS.some((id) => id === value);
}
