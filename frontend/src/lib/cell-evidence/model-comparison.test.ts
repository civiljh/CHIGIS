import { describe, expect, it } from "vitest";
import type { ModelComparison, ModelDifference } from "@/lib/api";
import {
  adoptionRows,
  comparisonTables,
  differenceRangeText,
  differenceText,
  includesZero,
  introSentences,
  withDirectionParticle,
} from "@/lib/cell-evidence/model-comparison";
import { makeMeta } from "@/test-utils/api-fixtures";

function comparison(): ModelComparison {
  const value = makeMeta().model_comparison;
  if (value === null) throw new Error("시험용 자료에 모델 비교가 없습니다.");
  return value;
}

const difference = (low: number, high: number): ModelDifference => ({ area_percent: 15, difference: 0, low, high });

function tableAt(value: ModelComparison, areaPercent: number) {
  const table = comparisonTables(value)?.find((item) => item.areaPercent === areaPercent);
  if (!table) throw new Error(`${areaPercent}% 표가 없습니다.`);
  return table;
}

const rowOf = (value: ModelComparison, areaPercent: number, key: string) => {
  const row = tableAt(value, areaPercent).rows.find((item) => item.key === key);
  if (!row) throw new Error(`${key} 줄이 없습니다.`);
  return row;
};

describe("비교 표", () => {
  it("1km 완충의 전체 지수로 상위 15%와 65% 표를 만들고, 줄은 응답의 모델 순서다", () => {
    const tables = comparisonTables(comparison());

    expect(tables?.map((table) => table.areaPercent)).toEqual([15, 65]);
    expect(tables?.[0]?.rows.map((row) => row.name)).toEqual([
      "지금 방식(구간별 비율)",
      "랜덤 포레스트",
      "XGBoost",
      "두 모델의 평균",
    ]);
    // 0m 완충(60·70·80·90)이나 환경 요소만 쓴 점수가 아니라 1km의 전체 지수다.
    expect(tables?.[0]?.rows.map((row) => row.captured?.site_percent)).toEqual([40, 41, 30, 52]);
    expect(tables?.[1]?.rows.map((row) => row.captured?.site_percent)).toEqual([80, 81, 70, 80]);
    expect(tables?.[0]?.rows.map((row) => row.difference?.difference ?? null)).toEqual([null, 1, -10, 12]);
    expect(tables?.[1]?.rows.map((row) => row.difference?.difference ?? null)).toEqual([null, 1, -10, 0]);
  });

  it("지금 방식의 줄만 기준이고, 모델의 값이 없는 것은 기준이 아니라 빈 값이다", () => {
    const value = comparison();
    expect(tableAt(value, 15).rows.map((row) => row.baseline)).toEqual([true, false, false, false]);

    const missing: ModelComparison = {
      ...value,
      by_buffer: value.by_buffer.map((entry) => ({
        ...entry,
        differences: { ...entry.differences, full: { ...entry.differences.full, xgboost: [] } },
      })),
    };
    expect(rowOf(missing, 15, "xgboost")).toMatchObject({ baseline: false, difference: null });
    expect(rowOf(missing, 15, "random_forest").difference?.difference).toBe(1);
  });

  it("비율이 null이거나 없는 값은 그대로 빈 값으로 둔다", () => {
    const value = comparison();
    const emptied: ModelComparison = {
      ...value,
      by_buffer: value.by_buffer.map((entry) => ({
        ...entry,
        full: {
          ...entry.full,
          current: entry.full.current.map((item) => ({ ...item, site_percent: null, low: null, high: null })),
          random_forest: [],
        },
      })),
    };

    expect(rowOf(emptied, 15, "current").captured).toEqual({ area_percent: 15, site_percent: null, low: null, high: null });
    expect(rowOf(emptied, 15, "random_forest").captured).toBeNull();
  });

  it("1km 완충의 결과가 없으면 표가 없다", () => {
    const value = comparison();
    expect(comparisonTables({ ...value, by_buffer: value.by_buffer.filter((entry) => entry.buffer_m !== 1000) })).toBeNull();
    expect(comparisonTables({ ...value, by_buffer: [] })).toBeNull();
  });
});

describe("차이", () => {
  it("범위가 0을 포함하는지 판단한다(끝이 정확히 0.0이면 포함한 것이다)", () => {
    expect(includesZero(difference(-1, 1))).toBe(true);
    expect(includesZero(difference(0, 2))).toBe(true);
    expect(includesZero(difference(-2, 0))).toBe(true);
    expect(includesZero(difference(0, 0))).toBe(true);
    expect(includesZero(difference(0.1, 2))).toBe(false);
    expect(includesZero(difference(-2, -0.1))).toBe(false);
  });

  it("부호를 붙이고 빼기에는 −를 쓴다. 0에는 부호가 없다", () => {
    expect(differenceText(1.3)).toBe("+1.3%p");
    expect(differenceText(-5.7)).toBe("−5.7%p");
    expect(differenceText(0)).toBe("0.0%p");
    expect(differenceText(-0)).toBe("0.0%p");
    // 반올림하면 0인 값
    expect(differenceText(-0.04)).toBe("0.0%p");
    expect(differenceRangeText(difference(-2.7, 3.6))).toBe("−2.7~+3.6%p");
    expect(differenceRangeText(difference(0, 2))).toBe("0.0~+2.0%p");
  });
});

describe("처음 두 문장", () => {
  it("모델 이름은 응답에서 가져오고, 지금 방식은 빼고 조사를 맞춘다", () => {
    expect(introSentences(comparison())).toEqual([
      "환경 유사도를 랜덤 포레스트, XGBoost, 두 모델의 평균으로 바꿔 같은 방법으로 확인했습니다.",
      "지금 보이는 위험도에는 이 모델들을 쓰지 않았습니다.",
    ]);

    const value = comparison();
    const renamed: ModelComparison = {
      ...value,
      models: value.models.map((model) => ({ ...model, name: `시험-${model.key}` })),
    };
    expect(introSentences(renamed)[0]).toContain("시험-random_forest, 시험-xgboost, 시험-ensemble로 바꿔");
  });

  it("받침에 따라 로와 으로를 고른다", () => {
    expect(withDirectionParticle("두 모델의 평균")).toBe("두 모델의 평균으로");
    expect(withDirectionParticle("랜덤 포레스트")).toBe("랜덤 포레스트로");
    // ㄹ 받침과 한글이 아닌 끝
    expect(withDirectionParticle("선형 모델")).toBe("선형 모델로");
    expect(withDirectionParticle("XGBoost")).toBe("XGBoost로");
  });
});

describe("채택 기준", () => {
  it("지금 방식을 뺀 모델마다 충족 여부를 응답의 모델 순서로 준다", () => {
    expect(adoptionRows(comparison())).toEqual([
      { key: "random_forest", name: "랜덤 포레스트", met: false },
      { key: "xgboost", name: "XGBoost", met: false },
      { key: "ensemble", name: "두 모델의 평균", met: false },
    ]);
  });

  it("충족한 모델이 있으면 그대로 준다(결과의 순서가 달라도 모델 순서)", () => {
    const value = comparison();
    const met: ModelComparison = {
      ...value,
      adoption: {
        ...value.adoption,
        models: [...value.adoption.models].reverse().map((item) => ({ ...item, met: item.key === "xgboost" })),
      },
    };

    expect(adoptionRows(met).map((row) => [row.key, row.met])).toEqual([
      ["random_forest", false],
      ["xgboost", true],
      ["ensemble", false],
    ]);
  });
});
