/** 구역, 비교, 보고서, 자료 품질, 유산의 관계의 두 언어 사전 (I18N-001B) */
import { describe, expect, it } from "vitest";
import { compareEn } from "@/lib/compare/messages.en";
import { compareKo } from "@/lib/compare/messages.ko";
import { graphEn } from "@/lib/graph/messages.en";
import { graphKo } from "@/lib/graph/messages.ko";
import { qualityEn } from "@/lib/quality/messages.en";
import { qualityKo } from "@/lib/quality/messages.ko";
import { reportEn } from "@/lib/report/messages.en";
import { reportKo } from "@/lib/report/messages.ko";
import { checkStatusEn, dataStatusEn, developmentTypeEn, exportFileEn, zoneEn, zoneKindEn } from "./messages.en";
import { checkStatusKo, dataStatusKo, developmentTypeKo, exportFileKo, zoneKindKo, zoneKo } from "./messages.ko";

const PAIRS: readonly (readonly [string, unknown, unknown])[] = [
  ["zone", zoneKo, zoneEn],
  ["exportFile", exportFileKo, exportFileEn],
  ["developmentType", developmentTypeKo, developmentTypeEn],
  ["checkStatus", checkStatusKo, checkStatusEn],
  ["zoneKind", zoneKindKo, zoneKindEn],
  ["dataStatus", dataStatusKo, dataStatusEn],
  ["compare", compareKo, compareEn],
  ["report", reportKo, reportEn],
  ["quality", qualityKo, qualityEn],
  ["graph", graphKo, graphEn],
];

interface Leaf {
  path: string;
  /** 글자면 "string", 함수면 인자 수 */
  kind: string;
  /** 함수에는 서로 다른 수를 넣어 만든 문장 */
  sentence: string;
}

function leaves(node: unknown, path: string): Leaf[] {
  if (typeof node === "string") return [{ path, kind: "string", sentence: node }];
  if (typeof node === "function") {
    // 자료 품질의 건수는 둘째 인자가 단위다(서버의 `record_unit`).
    const args = path === "quality.recordCount" ? ["71", "records"] : ["71", "72", "73", "74", "75", "76"];
    const made: unknown = (node as (...args: unknown[]) => unknown)(...args);
    return [{ path, kind: `function(${node.length})`, sentence: String(made) }];
  }
  return Object.entries(node as Record<string, unknown>).flatMap(([key, value]) => leaves(value, `${path}.${key}`));
}

const numbers = (sentence: string): string[] => (sentence.match(/\d+(?:\.\d+)?/g) ?? []).sort();

describe.each(PAIRS)("%s 사전", (name, ko, en) => {
  const korean = leaves(ko, name);
  const english = leaves(en, name);
  const shape = (list: readonly Leaf[]) => list.map(({ path, kind }) => `${path}: ${kind}`);

  it("두 언어의 모양이 같고 빈 문장이 없다", () => {
    expect(shape(english)).toEqual(shape(korean));
    for (const { sentence } of [...korean, ...english]) expect(sentence.trim()).not.toBe("");
  });

  it("영어에는 한글이 없다", () => {
    expect(english.filter(({ sentence }) => /[가-힣ㄱ-ㅎㅏ-ㅣ]/.test(sentence))).toEqual([]);
  });

  it("두 언어의 문장에 같은 수가 있다", () => {
    const written = (list: readonly Leaf[]) => Object.fromEntries(list.map(({ path, sentence }) => [path, numbers(sentence)]));
    expect(written(english)).toEqual(written(korean));
  });

  it("영어의 수와 단위는 띄운다", () => {
    expect(english.filter(({ sentence }) => /\d(?:m|km|m²|㎡|m³|㎥)(?![A-Za-z])/.test(sentence))).toEqual([]);
  });

  it("확률이나 정확한 위치를 말할 때는 아니라고만 한다", () => {
    const claims = english.filter(({ sentence }) => /probabilit|exact (?:location|position)|accura/i.test(sentence));
    for (const { sentence } of claims) expect(sentence).toMatch(/\b(?:not|never|no)\b/i);
  });
});
