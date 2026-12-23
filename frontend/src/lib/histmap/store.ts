/** 과거 지도의 화면 상태. 새로 고치면 처음 값으로 돌아간다(저장하지 않는다). */
import { create } from "zustand";
import type { HistoryMap } from "@/lib/api";

export type HistoryLoad =
  | { status: "idle" | "loading" }
  /** 만들지 않았거나 이 기능이 없는 서버. 화면에 아무것도 두지 않는다. */
  | { status: "absent" }
  | { status: "ready"; map: HistoryMap }
  | { status: "error"; message: string; retrying: boolean };

export interface HistoryState {
  load: HistoryLoad;
  shown: boolean;
  /** 0–1 */
  opacity: number;
  tileFailed: boolean;
  /** 늘어나면 지도 파일을 다시 받는다. */
  tileRetry: number;
  setShown: (shown: boolean) => void;
  setOpacity: (opacity: number) => void;
  setTileFailed: (failed: boolean) => void;
  retryTiles: () => void;
}

export const HISTORY_OPACITY = 0.7;

export const initialHistoryState = {
  load: { status: "idle" },
  shown: false,
  opacity: HISTORY_OPACITY,
  tileFailed: false,
  tileRetry: 0,
} satisfies Partial<HistoryState>;

export const useHistoryStore = create<HistoryState>()((set) => ({
  ...initialHistoryState,
  setShown: (shown) => set({ shown, tileFailed: false }),
  setOpacity: (opacity) => set({ opacity: Math.min(1, Math.max(0, opacity)) }),
  setTileFailed: (tileFailed) => set({ tileFailed }),
  retryTiles: () => set((state) => ({ tileFailed: false, tileRetry: state.tileRetry + 1 })),
}));
