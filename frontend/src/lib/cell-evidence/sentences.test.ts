import { describe, expect, it } from "vitest";
import type { CellType, Factor } from "@/lib/api";
import {
  autoOpenType,
  basisSentences,
  compareShares,
  factorShares,
  farNoteText,
  hasFarWarning,
  nearestText,
  rangeText,
  usesEnvironment,
  withObjectParticle,
} from "@/lib/cell-evidence/sentences";
import { makeCell } from "@/test-utils/api-fixtures";

const factor = (overrides: Partial<Factor> = {}): Factor => ({
  feature: "elevation_m",
  name: "표고",
  value: 43.9,
  unit: "m",
  range_min: null,
  range_max: 50,
  site_percent: 31,
  area_percent: 12.4,
  ...overrides,
});

describe("rangeText", () => {
  it("아래 끝이 없으면 미만, 위 끝이 없으면 이상, 둘 다 있으면 범위를 적는다", () => {
    expect(rangeText(null, 50, "m")).toBe("50m 미만");
    expect(rangeText(400, null, "m")).toBe("400m 이상");
    expect(rangeText(5, 15, "m")).toBe("5m 이상 15m 미만");
    expect(rangeText(3, 6, "°")).toBe("3° 이상 6° 미만");
    expect(rangeText(1100, 1600, "m")).toBe("1,100m 이상 1,600m 미만");
  });

  it("양 끝이 모두 없으면 구간 문구를 만들지 않는다", () => {
    expect(rangeText(null, null, "m")).toBeNull();
  });
});

describe("compareShares", () => {
  it("유산 비율이 크면 많은 조건, 작으면 적은 조건", () => {
    expect(compareShares(31, 12.4)).toBe("more");
    expect(compareShares(12.4, 31)).toBe("less");
  });

  it("보이는 숫자(소수 첫째 자리)가 같으면 차이가 없는 조건이다", () => {
    expect(compareShares(12.44, 12.36)).toBe("same");
    expect(compareShares(0, 0)).toBe("same");
    expect(compareShares(0.04, 0)).toBe("same");
  });
});

describe("factorShares", () => {
  it("두 비율과 구간을 한 문장으로 만든다", () => {
    expect(factorShares(factor())).toEqual({
      sitePercent: 31,
      areaPercent: 12.4,
      comparison: "more",
      sentence: "이 유형 유산의 31.0%, 시 면적의 12.4%가 같은 구간(50m 미만)에 있습니다.",
      label: "유산이 상대적으로 많은 조건",
    });
  });

  it("비교 결과에 따라 지시서의 문구를 붙인다", () => {
    expect(factorShares(factor({ site_percent: 3 }))?.label).toBe("유산이 상대적으로 적은 조건");
    expect(factorShares(factor({ site_percent: 12.4 }))?.label).toBe("차이가 없는 조건");
  });

  it("비율이 0%여도 '없다'고 쓰지 않고 숫자 그대로 적는다", () => {
    const result = factorShares(factor({ site_percent: 0, range_min: 400, range_max: null }));
    expect(result?.sentence).toBe("이 유형 유산의 0.0%, 시 면적의 12.4%가 같은 구간(400m 이상)에 있습니다.");
    expect(result?.sentence).not.toMatch(/없/);
  });

  it("구간의 끝이 모두 없으면 괄호를 빼고 적는다", () => {
    expect(factorShares(factor({ range_max: null }))?.sentence).toBe(
      "이 유형 유산의 31.0%, 시 면적의 12.4%가 같은 구간에 있습니다.",
    );
  });

  it.each([
    ["site_percent", factor({ site_percent: null })],
    ["area_percent", factor({ area_percent: null })],
  ])("%s가 null이면 비교를 만들지 않는다(0으로 바꾸지 않는다)", (_name, value) => {
    expect(factorShares(value)).toBeNull();
  });
});

describe("withObjectParticle", () => {
  it.each([
    ["입지 규칙", "입지 규칙을"],
    ["근접도", "근접도를"],
    ["환경 유사도", "환경 유사도를"],
    ["AI", "AI을(를)"],
  ])("%s → %s", (word, expected) => {
    expect(withObjectParticle(word)).toBe(expected);
  });
});

describe("basisSentences", () => {
  const [living, buddhist, fortress] = makeCell().types as readonly [CellType, CellType, CellType];

  it("요소 세 개를 같은 비중으로 평균했다고 이름을 모두 적는다", () => {
    expect(basisSentences(living)).toEqual([
      "환경 유사도, 근접도, 입지 규칙을 같은 비중으로 평균한 뒤 경주시 안의 순위로 바꾼 값입니다.",
    ]);
  });

  it("요소가 둘이면 둘만 적는다", () => {
    expect(basisSentences(buddhist)).toEqual([
      "환경 유사도, 근접도를 같은 비중으로 평균한 뒤 경주시 안의 순위로 바꾼 값입니다.",
    ]);
  });

  it("표본이 적어 거리만 쓴 유형은 그 이유를 적고 평균이라고 하지 않는다", () => {
    expect(basisSentences(fortress)).toEqual([
      "지정유산이 8건뿐이라 거리만으로 계산했습니다.",
      "점수는 경주시 안의 순위입니다.",
    ]);
    expect(basisSentences({ ...fortress, site_count: 1234 })[0]).toBe(
      "지정유산이 1,234건뿐이라 거리만으로 계산했습니다.",
    );
  });

  it("표본이 적지 않은데 요소가 하나면 그 요소만 적는다", () => {
    expect(basisSentences({ ...fortress, small_sample: false })).toEqual([
      "근접도만으로 계산해 경주시 안의 순위로 바꾼 값입니다.",
    ]);
  });

  it("표본이 적어도 다른 요소가 쓰였으면 '거리만'이라고 하지 않는다", () => {
    expect(basisSentences({ ...buddhist, small_sample: true }).join(" ")).not.toMatch(/거리만/);
  });
});

describe("nearestText", () => {
  it("거리가 0이면 구역과 겹친다고 적는다", () => {
    expect(nearestText(0)).toBe("이 격자가 같은 유형 유산의 구역과 겹칩니다.");
  });

  it("거리를 m나 km로 적는다", () => {
    expect(nearestText(591)).toBe("같은 유형에서 가장 가까운 유산까지 591m");
    expect(nearestText(2848.5)).toBe("같은 유형에서 가장 가까운 유산까지 2.8km");
  });
});

describe("hasFarWarning", () => {
  it("far_from_known_sites 경고가 있을 때만 참이다", () => {
    expect(hasFarWarning(makeCell())).toBe(false);
    expect(hasFarWarning(makeCell({ warnings: [{ code: "other", message: "x" }] }))).toBe(false);
    expect(hasFarWarning(makeCell({ warnings: [{ code: "far_from_known_sites", message: "x" }] }))).toBe(true);
  });
});

describe("먼 격자에서 펼칠 유형과 안내", () => {
  const far = [{ code: "far_from_known_sites", message: "x" }];
  const lowered = "가까이에 알려진 유산이 없다는 이유로 낮아진 점수일 수 있습니다.";
  const byKey = (key: CellType["key"]) => {
    const type = makeCell().types.find((item) => item.key === key);
    if (type === undefined) throw new Error(`시험 자료에 ${key} 유형이 없습니다.`);
    return type;
  };

  it("환경 유사도 요소가 있는 유형인지 본다", () => {
    expect(usesEnvironment(byKey("living"))).toBe(true);
    expect(usesEnvironment(byKey("fortress"))).toBe(false);
  });

  it("먼 격자에서는 응답 순서로 환경 유사도를 쓰는 첫 유형을 고른다", () => {
    expect(autoOpenType(makeCell({ warnings: far }))).toBe("living");
    expect(autoOpenType(makeCell({ warnings: far, types: [byKey("fortress"), byKey("tomb"), byKey("living")] }))).toBe("tomb");
  });

  it("먼 격자가 아니거나 환경 유사도를 쓰는 유형이 없으면 고르지 않는다", () => {
    expect(autoOpenType(makeCell())).toBeNull();
    expect(autoOpenType(makeCell({ warnings: far, types: [byKey("fortress")] }))).toBeNull();
  });

  it("'환경 유사도를 함께 보세요.'는 그 유형에 환경 유사도가 있을 때만 붙인다", () => {
    expect(farNoteText(true)).toBe(`${lowered} 환경 유사도를 함께 보세요.`);
    expect(farNoteText(false)).toBe(lowered);
  });
});
