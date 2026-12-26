/**
 * 위성 임베딩 비교 결과(`GET /api/v1/embedding`)를 "정보"의 표와 판정으로 바꾸는 순수 함수.
 * 비교한 방법들은 위험도에 쓰지 않는다. 비율은 빼 놓은 유산 가운데 그 면적에 들어온 비율이다.
 */
import type {
  EmbeddingCaptured,
  EmbeddingDifference,
  EmbeddingModel,
  EmbeddingModelKey,
  EmbeddingResult,
} from "@/lib/api/embedding";
import { COMPARISON_AREA_PERCENTS, COMPARISON_BUFFER_M } from "@/lib/cell-evidence/model-comparison";
import { embeddingMessages } from "./messages";

export type ScoreKind = "full" | "environment_only";
export const SCORE_KINDS: readonly ScoreKind[] = ["full", "environment_only"];

export interface EmbeddingRow {
  key: EmbeddingModelKey;
  /** 참고로만 싣는 방법의 이름에는 "(참고)"가 붙는다. */
  name: string;
  captured: EmbeddingCaptured | null;
  /** 다른 줄이 견주는 기준(지금 방식)인가 */
  baseline: boolean;
  /** 기준 줄이거나 값이 없으면 `null` */
  difference: EmbeddingDifference | null;
  /** 채택 기준을 적용하지 않는 까닭. 참고로만 싣는 방법에만 있다. */
  referenceReason: string | null;
}

export interface EmbeddingTable {
  areaPercent: number;
  rows: EmbeddingRow[];
}

const atArea = <T extends { area_percent: number }>(list: readonly T[], areaPercent: number): T | null =>
  list.find((item) => item.area_percent === areaPercent) ?? null;

/** 서버의 이름에 참고 표시가 이미 있으면(언어가 어느 쪽이든) 두 번 붙이지 않는다. */
export function referenceName(name: string): string {
  const marked = ["(참고)", "(for reference)"].some((marker) => name.includes(marker));
  return marked ? name : `${name}${embeddingMessages.reference}`;
}

/** 지금 방식은 `judged`가 `false`여도 참고 방법이 아니라 기준이다. */
const isReference = ({ key, judged }: EmbeddingModel): boolean => !judged && key !== "current";

/** 화면에 적는 방법 이름. 표와 방법 설명이 같은 규칙을 쓴다. */
const shownName = (model: EmbeddingModel): string => (isReference(model) ? referenceName(model.name) : model.name);

/** 견준 방법의 이름과 서버의 설명 */
export function comparedMethods({ models }: EmbeddingResult): Pick<EmbeddingModel, "key" | "name" | "description">[] {
  return models.map((model) => ({ key: model.key, name: shownName(model), description: model.description }));
}

/** 고른 점수의 1km 완충 결과. 그 거리의 결과가 없으면 `null` */
export function embeddingTables(result: EmbeddingResult, kind: ScoreKind): EmbeddingTable[] | null {
  const entry = result.by_buffer.find((item) => item.buffer_m === COMPARISON_BUFFER_M);
  if (entry === undefined) return null;
  return COMPARISON_AREA_PERCENTS.map((areaPercent) => ({
    areaPercent,
    rows: result.models.map((model) => {
      const { key } = model;
      return {
        key,
        name: shownName(model),
        captured: atArea(entry[kind][key], areaPercent),
        baseline: key === "current",
        difference: key === "current" ? null : atArea(entry.differences[kind][key], areaPercent),
        referenceReason: result.adoption.not_applied.find((item) => item.key === key)?.reason ?? null,
      };
    }),
  }));
}

/** 채택 기준을 적용한 방법 가운데 하나라도 충족했는가 */
export function adoptionMet(result: EmbeddingResult): boolean {
  return result.adoption.models.some((item) => item.met);
}

export function modelName(result: EmbeddingResult, key: EmbeddingModelKey): string {
  return result.models.find((model) => model.key === key)?.name ?? key;
}
