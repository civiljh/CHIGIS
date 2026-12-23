/** 지도에서 그리거나 고치는 중인 상태와 알림. 지도를 다루는 일은 draw-controller가 한다. */
import { create } from "zustand";

export type DrawingKind = "polygon" | "circle" | "freehand";

export type DrawSession =
  | { type: "draw"; shape: DrawingKind }
  | { type: "edit"; zoneId: string; deleting: boolean };

export interface DrawState {
  session: DrawSession | null;
  /** 지금 모양의 문제나 알림. 그리기 띠에 보인다. */
  problem: string | null;
  /** 그리기가 실패로 끝난 까닭. 닫을 때까지 띠에 남는다. */
  failure: string | null;
  /** 화면 읽기 프로그램에 읽어 줄 말. id가 바뀌면 같은 말도 다시 읽는다. */
  announcement: { id: number; text: string };
}

export function initialDrawState(): DrawState {
  return { session: null, problem: null, failure: null, announcement: { id: 0, text: "" } };
}

export const useDrawStore = create<DrawState>()(initialDrawState);

export function announce(text: string): void {
  useDrawStore.setState(({ announcement }) => ({ announcement: { id: announcement.id + 1, text } }));
}

export const editingZoneId = ({ session }: DrawState): string | null =>
  session?.type === "edit" ? session.zoneId : null;
