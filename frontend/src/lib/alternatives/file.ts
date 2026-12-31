/**
 * 계획을 파일로 주고받는다. 파일은 이 브라우저에서만 읽는다. 오류를 남길 때 파일의 내용이나 좌표를 넣지 않는다.
 */
import { readDocument, writeDocument, type DocumentFailure } from "./document";
import type { Plan } from "./model";
import { asImported } from "./operations";

export const MAX_FILE_BYTES = 5 * 1024 * 1024;
export const PLAN_MIME_TYPE = "application/json";

const koreaTime = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** 파일 이름에는 때만 넣는다(계획·구역의 이름을 넣지 않는다). 한국 시간이다. */
export function planFileName(now: Date): string {
  const parts = koreaTime.formatToParts(now);
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value;
  return `chigis-plan-${part("year")}${part("month")}${part("day")}-${part("hour")}${part("minute")}.json`;
}

export function planFile(plan: Plan, now: Date): { name: string; text: string } {
  return { name: planFileName(now), text: writeDocument(plan, now) };
}

export type ImportFailure = DocumentFailure | { reason: "tooBig" | "readFailed" };
export type ImportResult = { ok: true; plan: Plan } | ({ ok: false } & ImportFailure);

export async function readPlanFile(file: File, now: Date): Promise<ImportResult> {
  if (file.size > MAX_FILE_BYTES) return { ok: false, reason: "tooBig" };
  let buffer: ArrayBuffer;
  try {
    buffer = await file.arrayBuffer();
  } catch {
    return { ok: false, reason: "readFailed" };
  }
  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(buffer);
  } catch {
    return { ok: false, reason: "notJson" };
  }
  const read = readDocument(text);
  return read.ok ? { ok: true, plan: asImported(read.plan, now) } : read;
}
