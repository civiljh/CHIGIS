/** 지도 이름표에 쓰는 유산의 영어 이름. 한 번 받아 두고, 받지 못하면 이름표를 원래(한국어) 이름으로 둔다. */
import { create } from "zustand";
import { ApiError } from "@/lib/api/errors";
import { getHeritageNames, type HeritageNames } from "@/lib/api/heritage-names";

export const useHeritageNamesStore = create<{ names: HeritageNames | null }>()(() => ({ names: null }));

let pending: Promise<void> | null = null;

/** 시험에서 처음 상태로 되돌린다. */
export function resetHeritageNames(): void {
  pending = null;
  useHeritageNamesStore.setState({ names: null });
}

/** 아직 받지 않았으면 받는다. 실패해도 거부하지 않는다(다음에 부를 때 다시 받아 본다). */
export function loadHeritageNames(): Promise<void> {
  if (useHeritageNamesStore.getState().names) return Promise.resolve();
  pending ??= getHeritageNames()
    .then(
      (names) => useHeritageNamesStore.setState({ names }),
      (error: unknown) => {
        if (!(error instanceof ApiError)) console.error("유산의 영어 이름을 받지 못했습니다.", error);
      },
    )
    .finally(() => {
      pending = null;
    });
  return pending;
}
