/**
 * 고른 주소 하나를 지도 위 찾기와 구역 칸이 함께 쓴다. 지도의 표시와 카드는 여기서 만들어진다.
 * 브라우저에 저장하지 않아 새로 고치면 사라진다.
 */
import { create } from "zustand";
import type { AddressMatch } from "@/lib/api/addresses";
import { useMapStore } from "@/lib/store";

/** 지도 위 찾기에서 골랐는지, 개발 구역 칸에서 골랐는지 */
export type ChoiceFrom = "map" | "zone";

export interface AddressChoice {
  match: AddressMatch;
  from: ChoiceFrom;
}

interface AddressState {
  choice: AddressChoice | null;
  /** 고른 주소의 범위로 지도를 옮긴다. */
  choose: (match: AddressMatch, from: ChoiceFrom) => void;
  clear: () => void;
}

export const useAddressStore = create<AddressState>()((set) => ({
  choice: null,
  choose: (match, from) => {
    set({ choice: { match, from } });
    useMapStore.getState().requestBounds(match.place.bounds);
  },
  clear: () => set({ choice: null }),
}));
