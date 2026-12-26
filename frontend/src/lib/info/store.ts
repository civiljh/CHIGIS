/** "정보" 패널의 화면 상태. 패널을 닫았다 열어도 남고, 새로 고치면 처음 값으로 돌아간다(저장하지 않는다). */
import { create } from "zustand";

/** 화면에 보이는 차례 */
export const INFO_GROUPS = ["guide", "cautions", "limits", "map", "sources"] as const;

export type InfoGroup = (typeof INFO_GROUPS)[number];

export interface InfoState {
  open: Readonly<Record<InfoGroup, boolean>>;
  setOpen: (group: InfoGroup, open: boolean) => void;
}

export const initialInfoState = {
  open: { guide: true, cautions: false, limits: false, map: false, sources: false },
} satisfies Partial<InfoState>;

export const useInfoStore = create<InfoState>()((set) => ({
  ...initialInfoState,
  setOpen: (group, open) => set((state) => ({ open: { ...state.open, [group]: open } })),
}));
