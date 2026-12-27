/** 지도에서 그리거나 고치는 중인 상태와 알림. 지도를 다루는 일은 draw-controller가 한다. */
import { create } from "zustand";
import type { PolygonGeometry } from "@/lib/api";
import type { EditNotice } from "./draw-engine";
import { zoneMessages } from "./messages";
import type { ShapeProblem } from "./shape";

export type DrawingKind = "polygon" | "circle" | "freehand";

export type DrawSession =
  | { type: "draw"; shape: DrawingKind }
  | { type: "edit"; zoneId: string; deleting: boolean };

/**
 * 알림의 종류와 값. 문장은 담아 두지 않고 보일 때 지금 언어로 만든다(`drawSentence`).
 * 담아 두면 언어를 바꿔도 앞의 언어가 남는다.
 */
export type DrawNote =
  | { kind: "hint"; hint: DrawingKind | "edit" | "delete" }
  | {
      kind: "notice";
      notice:
        | EditNotice
        | "saved"
        | "unchanged"
        | "drawCancelled"
        | "editCancelled"
        | "basemapChanged"
        | "screenChanged"
        | "unavailable"
        | "needThreePoints";
    }
  | { kind: "created"; name: string }
  | { kind: "problem"; problem: ShapeProblem; editing: boolean }
  | { kind: "full"; max: number };

export function drawSentence(note: DrawNote | null): string {
  if (note === null) return "";
  const text = zoneMessages.drawing;
  switch (note.kind) {
    case "hint":
      return text.hints[note.hint];
    case "notice":
      return text.notices[note.notice];
    case "created":
      return text.notices.created(note.name);
    case "problem":
      return (note.editing ? text.editProblems : text.problems)[note.problem];
    case "full":
      return zoneMessages.list.full(note.max);
  }
}

/** 다시 그려 달라고 알릴 까닭 */
export type LostDraft = "basemapChanged" | "screenChanged";

/** 다른 화면에 다녀오는 동안 맡아 두는 그리기·편집 */
export interface ParkedDrawing {
  session: DrawSession;
  original: PolygonGeometry | null;
  working: PolygonGeometry | null;
  lostDraft: LostDraft | null;
}

export interface DrawState {
  session: DrawSession | null;
  parked: ParkedDrawing | null;
  /** 지금 모양의 문제나 알림. 그리기 띠에 보인다. */
  problem: DrawNote | null;
  /** 그리기가 실패로 끝난 까닭. 닫을 때까지 띠에 남는다. */
  failure: DrawNote | null;
  /** 화면 읽기 프로그램에 읽어 줄 말. id가 바뀌면 같은 말도 다시 읽는다. */
  announcement: { id: number; note: DrawNote | null };
}

export function initialDrawState(): DrawState {
  return { session: null, parked: null, problem: null, failure: null, announcement: { id: 0, note: null } };
}

export const useDrawStore = create<DrawState>()(initialDrawState);

export function announce(note: DrawNote): void {
  useDrawStore.setState(({ announcement }) => ({ announcement: { id: announcement.id + 1, note } }));
}

export const editingZoneId = ({ session }: DrawState): string | null =>
  session?.type === "edit" ? session.zoneId : null;
