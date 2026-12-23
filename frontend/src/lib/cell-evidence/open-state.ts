/**
 * 근거 화면의 펼침 상태. 다른 격자를 고르면 화면이 새로 그려지므로 화면 밖에 둔다.
 */
import { create } from "zustand";
import type { HeritageTypeKey } from "@/lib/api";

export type EvidenceSection = "types" | "confidence" | "terrain" | "missing" | "sources";

export interface EvidenceOpenState {
  sections: Readonly<Record<EvidenceSection, boolean>>;
  types: Readonly<Partial<Record<HeritageTypeKey, boolean>>>;
  /** 알려진 유산에서 먼 격자는 한 유형을 저절로 펼쳐 보인다. 그런 격자에서 사용자가 접으면 끈다. */
  farAutoOpen: boolean;
  setSection: (section: EvidenceSection, open: boolean) => void;
  setType: (key: HeritageTypeKey, open: boolean, options: { farAuto: boolean }) => void;
}

export const initialEvidenceOpenState = {
  sections: { types: true, confidence: false, terrain: false, missing: false, sources: false },
  types: {},
  farAutoOpen: true,
} satisfies Partial<EvidenceOpenState>;

export const useEvidenceOpenStore = create<EvidenceOpenState>()((set) => ({
  ...initialEvidenceOpenState,
  setSection: (section, open) => set((state) => ({ sections: { ...state.sections, [section]: open } })),
  setType: (key, open, { farAuto }) =>
    set((state) => ({
      types: { ...state.types, [key]: open },
      farAutoOpen: farAuto ? open : state.farAutoOpen,
    })),
}));

/** `farAuto`는 알려진 유산에서 먼 격자에서 저절로 펼치는 유형(`autoOpenType`)이라는 뜻이다. */
export function isTypeOpen(
  state: Pick<EvidenceOpenState, "types" | "farAutoOpen">,
  key: HeritageTypeKey,
  farAuto: boolean,
): boolean {
  const chosen = state.types[key] ?? false;
  return farAuto ? chosen || state.farAutoOpen : chosen;
}
