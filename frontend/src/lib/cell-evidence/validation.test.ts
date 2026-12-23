import { describe, expect, it } from "vitest";
import type { Captured, Validation } from "@/lib/api";
import {
  comparisonName,
  distanceRows,
  intervalText,
  methodSentences,
  validationRows,
} from "@/lib/cell-evidence/validation";
import { makeMeta } from "@/test-utils/api-fixtures";

function validation(overrides: Partial<Validation> = {}): Validation {
  const base = makeMeta().validation;
  if (base === null) throw new Error("fixture");
  return { ...base, ...overrides };
}

const captured = (area_percent: number, site_percent: number | null, low: number | null, high: number | null): Captured => ({
  area_percent,
  site_percent,
  low,
  high,
});

describe("validationRows", () => {
  it("면적 비율마다 전체 지수, 근접도만, 무작위를 나란히 놓는다", () => {
    const rows = validationRows(validation());

    expect(rows.map((row) => row.areaPercent)).toEqual([5, 15, 35, 65]);
    expect(rows[1]).toEqual({
      areaPercent: 15,
      full: captured(15, 50, 40, 60),
      proximityOnly: captured(15, 46, 36, 56),
      random: captured(15, 15, null, null),
    });
  });

  it("순번이 아니라 면적 비율과 key로 찾는다", () => {
    const base = validation();
    const shuffled = validation({
      comparisons: [...base.comparisons].reverse().map((entry) => ({ ...entry, captured: [...entry.captured].reverse() })),
    });

    expect(validationRows(shuffled)).toEqual(validationRows(base));
  });

  it("비교 결과가 없으면 null로 둔다", () => {
    const rows = validationRows(validation({ comparisons: [] }));
    expect(rows[0]).toMatchObject({ proximityOnly: null, random: null });
  });
});

describe("distanceRows", () => {
  it("뺀 거리가 0인 결과를 빼고, 가까운 거리부터 상위 15% 면적만 적는다", () => {
    const rows = distanceRows(validation({ by_distance: [...validation().by_distance].reverse() }));

    expect(rows.map((row) => row.bufferM)).toEqual([1000, 2000, 3000, 5000]);
    expect(rows[0]).toMatchObject({
      full: captured(15, 50, 40, 60),
      environmentOnly: captured(15, 30, 20, 40),
      belowRandom: false,
    });
  });

  it("전체 지수가 무작위(면적 비율)보다 낮으면 표시한다", () => {
    const base = validation().by_distance;
    const rows = distanceRows(
      validation({
        by_distance: base.map((entry) =>
          entry.buffer_m === 5000
            ? { ...entry, full: [captured(15, 4.4, 2, 8.2)] }
            : entry.buffer_m === 3000
              ? { ...entry, full: [captured(15, 15, 10, 20)] }
              : entry,
        ),
      }),
    );

    expect(rows.map((row) => row.belowRandom)).toEqual([false, false, false, true]);
  });

  it("값이 null이면 낮다고 판단하지 않는다", () => {
    const base = validation().by_distance;
    const rows = distanceRows(
      validation({ by_distance: base.map((entry) => ({ ...entry, full: [captured(15, null, null, null)] })) }),
    );
    expect(rows.every((row) => !row.belowRandom)).toBe(true);
  });
});

describe("intervalText", () => {
  it("90% 범위를 적고, 끝이 하나라도 없으면 null", () => {
    expect(intervalText(captured(15, 48.3, 27.7, 61.8))).toBe("27.7–61.8%");
    expect(intervalText(captured(15, 48.3, null, 61.8))).toBeNull();
    expect(intervalText(captured(15, 48.3, 27.7, null))).toBeNull();
  });
});

describe("comparisonName", () => {
  it("서버가 준 이름을 쓰고 없으면 대신할 이름을 쓴다", () => {
    expect(comparisonName(validation(), "proximity_only", "대신")).toBe("근접도만 쓴 경우");
    expect(comparisonName(validation(), "nothing", "대신")).toBe("대신");
  });
});

describe("methodSentences", () => {
  it("방법 문장은 그대로 쓰고 유산 수, 블록 수, 완충 거리를 응답 값으로 적는다", () => {
    expect(methodSentences(validation())).toEqual([
      "확인 방법은 ‘시험용 검증 방법’이며, 유산 138건을 유산이 있는 블록 10곳으로 나눠 확인했습니다.",
      "블록마다 그 안의 유산과, 그 유산에서 1km 안에 있는 유산까지 숨기고 계산해, 그 블록의 유산이 점수가 높은 땅에 들어왔는지 봤습니다.",
    ]);
  });

  it("완충 거리가 0이면 그 말을 뺀다", () => {
    expect(methodSentences(validation({ buffer_m: 0 }))[1]).toBe(
      "블록마다 그 안의 유산을 숨기고 계산해, 그 블록의 유산이 점수가 높은 땅에 들어왔는지 봤습니다.",
    );
  });
});
