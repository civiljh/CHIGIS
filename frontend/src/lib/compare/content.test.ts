import { describe, expect, it } from "vitest";
import type { ZoneAnalysis, ZoneConditions } from "@/lib/api";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { SQUARE } from "@/lib/zone/testing";
import { makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { buildComparison, type CompareCell, type Comparison } from "./content";

const base = makeZoneAnalysis();

interface EntryOptions {
  analysis?: Partial<ZoneAnalysis>;
  conditions?: Partial<Required<ZoneConditions>>;
  bufferM?: number;
  area?: number;
}

/** 시험용 분석 결과 하나. 조건과 주변 거리는 서버가 돌려주는 값을 바꾼다. */
function entry(name: string, { analysis, conditions, bufferM, area }: EntryOptions = {}): ZoneReportInput {
  const made = makeZoneAnalysis(analysis);
  const merged: ZoneAnalysis = {
    ...made,
    zone: area === undefined ? made.zone : { ...made.zone, area_m2: area },
    surroundings: bufferM === undefined ? made.surroundings : { ...made.surroundings, buffer_m: bufferM },
    impact: { ...made.impact, conditions: { ...made.impact.conditions, ...conditions } },
  };
  return {
    zone: { name, geometry: SQUARE },
    request: { name, geometry: SQUARE, conditions: merged.impact.conditions },
    analysis: merged,
  };
}

const heritageWith = (heritage: Partial<ZoneAnalysis["heritage"]>) => ({ heritage: { ...base.heritage, ...heritage } });
const zoneWith = (zone: Partial<ZoneAnalysis["zone"]>) => ({ zone: { ...base.zone, ...zone } });
const impactWith = (impact: Partial<ZoneAnalysis["impact"]>) => ({ impact: { ...base.impact, ...impact } });

const rowOf = (comparison: Comparison, group: string, key: string) =>
  comparison.groups.find((item) => item.key === group)?.rows.find((item) => item.key === key);

function text(cell: CompareCell): string {
  if (cell.kind !== "text") throw new Error("글이 아닌 칸입니다.");
  return cell.lines.join(" | ");
}

const cells = (comparison: Comparison, group: string, key: string) => rowOf(comparison, group, key)!.cells.map(text);

const two = () => buildComparison([entry("구역 1"), entry("구역 2")]);

describe("표의 묶음", () => {
  it("정해진 순서로 묶음과 행을 만들고, 행마다 구역 수만큼 칸을 둔다", () => {
    const comparison = two();

    expect(comparison.groups.map((group) => group.heading)).toEqual([
      "구역",
      "위험도",
      "데이터 신뢰도",
      "예측 불확실성",
      "지정유산",
      "개발 영향",
      "확인할 사항",
      "조사 우선순위 의견",
    ]);
    expect(comparison.groups.map((group) => group.rows.map((row) => row.label))).toEqual([
      ["면적", "분석한 비율", "개발 유형", "건축면적", "도로·기반시설 면적", "지상 층수", "지하 층수", "굴착 깊이", "주변 거리", "주의 문장"],
      ["등급별 면적 비율", "‘높음’ 이상 비율", "평균", "최고", "고분·묘 위험도", "불교유산 위험도", "성곽·관아 위험도", "생활·생산·기타 위험도"],
      ["등급별 면적 비율", "평균", "가장 낮은 값"],
      ["등급별 면적 비율", "평균", "가장 높은 값"],
      ["겹치는 지정·보호구역", "주변의 지정·보호구역(겹치는 것 제외)", "가장 가까운 유산까지 거리"],
      ["굴착 예상 면적", "‘높음’ 이상 구간", "겹쳐 굴착될 수 있는 범위"],
      ["해당할 수 있음", "지금 자료로는 해당하지 않음", "확인 필요"],
      ["의견"],
    ]);
    for (const group of comparison.groups) {
      for (const row of group.rows) expect(row.cells, row.label).toHaveLength(2);
    }
  });

  it("열은 받은 순서 그대로이고 점수가 높아도 앞으로 옮기지 않는다", () => {
    const low = entry("가", { analysis: { inside: { ...base.inside, risk: { ...base.inside.risk, mean: 10 } } } });
    const high = entry("나", { analysis: { inside: { ...base.inside, risk: { ...base.inside.risk, mean: 99 } } } });

    const comparison = buildComparison([low, high]);

    expect(comparison.labels).toEqual(["가", "나"]);
    expect(cells(comparison, "risk", "mean")).toEqual(["10.0", "99.0"]);
  });

  it("지표의 등급 칸은 응답의 등급표를 그대로 넘긴다", () => {
    const comparison = two();

    for (const [group, shares] of [
      ["risk", base.inside.risk.classes],
      ["confidence", base.inside.confidence.classes],
      ["uncertainty", base.inside.uncertainty.classes],
    ] as const) {
      expect(rowOf(comparison, group, "classes")!.cells[0]).toEqual({
        kind: "shares",
        metric: group,
        shares,
        label: expect.stringContaining("구역 1"),
      });
    }
  });
});

describe("구역 묶음", () => {
  it("면적, 분석한 비율, 개발 유형과 조건을 결과 화면의 표기로 적는다", () => {
    const comparison = two();

    expect(cells(comparison, "zone", "area")).toEqual(["52,340㎡", "52,340㎡"]);
    expect(cells(comparison, "zone", "analyzedShare")[0]).toBe("97.4%");
    expect(cells(comparison, "zone", "developmentType")[0]).toBe("주택");
    expect(cells(comparison, "zone", "buildingArea")[0]).toBe("12,000㎡");
    expect(cells(comparison, "zone", "infrastructureArea")[0]).toBe("3,000㎡");
    expect(cells(comparison, "zone", "floorsAbove")[0]).toBe("15층");
    expect(cells(comparison, "zone", "floorsBelow")[0]).toBe("2층");
    expect(cells(comparison, "zone", "depth")[0]).toBe("8m");
    expect(cells(comparison, "zone", "buffer")[0]).toBe("500m");
  });

  it("전부 분석했으면 비율이 100%다", () => {
    const whole = entry("a", { analysis: zoneWith({ excluded_area_m2: 0, outside_area_m2: 0 }) });

    expect(cells(buildComparison([whole, whole]), "zone", "analyzedShare")).toEqual(["100%", "100%"]);
  });

  it("입력하지 않은 값은 '입력 안 함'이고 0은 0으로 적는다", () => {
    const empty = entry("a", {
      conditions: {
        building_area_m2: null,
        infrastructure_area_m2: 0,
        floors_above: null,
        floors_below: 0,
        excavation_depth_m: null,
      },
    });
    const comparison = buildComparison([empty, entry("b", { conditions: { excavation_depth_m: 2.5 } })]);

    expect(cells(comparison, "zone", "buildingArea")[0]).toBe("입력 안 함");
    expect(cells(comparison, "zone", "infrastructureArea")[0]).toBe("0㎡");
    expect(cells(comparison, "zone", "floorsAbove")[0]).toBe("입력 안 함");
    expect(cells(comparison, "zone", "floorsBelow")[0]).toBe("0층");
    expect(cells(comparison, "zone", "depth")).toEqual(["입력 안 함", "2.5m"]);
  });

  it("주의 문장은 서버 문장 그대로이고, 없는 구역은 '없음'이다", () => {
    const quiet = entry("a", { analysis: { warnings: [] } });
    const noisy = entry("b", {
      analysis: {
        warnings: [
          { code: "x", message: "첫째 주의 문장입니다." },
          { code: "y", message: "둘째 주의 문장입니다." },
        ],
      },
    });

    expect(cells(buildComparison([quiet, noisy]), "zone", "warnings")).toEqual([
      "없음",
      "첫째 주의 문장입니다. | 둘째 주의 문장입니다.",
    ]);
  });

  it("고른 구역 모두에 주의 문장이 없으면 행을 뺀다", () => {
    const quiet = () => entry("a", { analysis: { warnings: [] } });

    expect(rowOf(buildComparison([quiet(), quiet()]), "zone", "warnings")).toBeUndefined();
  });
});

describe("세 지표", () => {
  it("'높음' 이상 비율은 등급표의 비율을 0.1 단위의 정수로 더한다", () => {
    const shares = base.inside.risk.classes.map((share, index) => ({ ...share, percent: [0, 0, 99.5, 0.3, 0.2][index]! }));
    const risk = { ...base.inside.risk, classes: shares };

    const comparison = buildComparison([entry("a", { analysis: { inside: { ...base.inside, risk } } }), entry("b")]);

    // b: 높음 29.4% + 매우 높음 11.8%
    expect(cells(comparison, "risk", "highShare")).toEqual(["0.5%", "41.2%"]);
  });

  it("평균, 최고, 최저를 점수 표기로 적는다", () => {
    const comparison = two();

    expect(cells(comparison, "risk", "mean")[0]).toBe("71.2");
    expect(cells(comparison, "risk", "max")[0]).toBe("93.4");
    expect(cells(comparison, "confidence", "mean")[0]).toBe("58.0");
    expect(cells(comparison, "confidence", "lowest")[0]).toBe("51.0");
    expect(cells(comparison, "uncertainty", "mean")[0]).toBe("14.0");
    expect(cells(comparison, "uncertainty", "highest")[0]).toBe("22.0");
  });

  it("유형 네 가지의 평균과 최고를 유형 이름으로 맞춰 적는다", () => {
    const reversed = { ...base.inside, types: [...base.inside.types].reverse() };

    const comparison = buildComparison([entry("a"), entry("b", { analysis: { inside: reversed } })]);

    expect(cells(comparison, "risk", "type-tomb")).toEqual(["평균 45.2 · 최고 80.1", "평균 45.2 · 최고 80.1"]);
    expect(cells(comparison, "risk", "type-living")[1]).toBe("평균 70.4 · 최고 91.0");
  });
});

describe("지정유산", () => {
  const overlaps = base.heritage.overlaps;

  it("겹치는 지정·보호구역의 수와 이름을 종류와 함께 적는다", () => {
    const both = heritageWith({ overlaps: [overlaps[0]!, { ...overlaps[0]!, zone: "protection" }] });

    const comparison = buildComparison([entry("a"), entry("b", { analysis: both })]);

    expect(cells(comparison, "heritage", "overlaps")).toEqual([
      "1개 | 시험용 유산 1(지정구역)",
      "2개 | 시험용 유산 1(지정구역) | 시험용 유산 1(보호구역)",
    ]);
  });

  it("주변의 수는 그 구역의 주변 거리와 함께 적는다", () => {
    const comparison = buildComparison([entry("a"), entry("b", { bufferM: 1000 })]);

    expect(cells(comparison, "heritage", "nearby")).toEqual(["주변 500m 안 1개", "주변 1.0km 안 1개"]);
  });

  it("가까운 유산까지의 거리를 적고, 겹치면 겹친다고 적는다", () => {
    const away = heritageWith({ nearest: { ...base.heritage.nearest!, distance_m: 1234.4 } });

    const comparison = buildComparison([entry("a"), entry("b", { analysis: away })]);

    expect(cells(comparison, "heritage", "nearest")).toEqual(["구역과 겹칩니다", "1.2km"]);
  });

  it("없는 것은 결과 화면의 문장으로 적고, 자료가 없어 모르는 것과 구별한다", () => {
    const none = entry("a", { analysis: heritageWith({ overlaps: [], nearby: [], nearest: null }) });

    const comparison = buildComparison([none, none]);

    expect(cells(comparison, "heritage", "overlaps")[0]).toBe("겹치는 지정·보호구역이 없습니다.");
    expect(cells(comparison, "heritage", "nearby")[0]).toBe("주변 500m 안에 더 있는 지정·보호구역이 없습니다.");
    expect(cells(comparison, "heritage", "nearest")[0]).toBe("지정·보호구역 자료가 없어 알 수 없습니다.");
  });
});

describe("개발 영향", () => {
  it("굴착 예상 면적, '높음' 이상 면적, 겹칠 수 있는 범위를 적는다", () => {
    const comparison = two();

    expect(cells(comparison, "impact", "excavation")[0]).toBe("15,000㎡");
    expect(cells(comparison, "impact", "highArea")[0]).toBe("21,000㎡");
    expect(cells(comparison, "impact", "overlapRange")[0]).toBe("0㎡–15,000㎡");
  });

  it("면적을 비워 전체로 가정한 값이면 그렇게 적는다", () => {
    const assumed = entry("a", { analysis: impactWith({ excavation_area_assumed: true }) });

    expect(cells(buildComparison([assumed, entry("b")]), "impact", "excavation")).toEqual([
      "15,000㎡ | 분석한 육지 전체를 굴착한다고 가정",
      "15,000㎡",
    ]);
  });

  it("'높음' 이상이 없으면 0㎡가 아니라 없다는 문장이고, 범위가 한 값이면 한 번만 적는다", () => {
    const none = entry("a", {
      analysis: impactWith({ high_risk_area_m2: 0, excavation_in_high_risk_m2: { min: 0, max: 0 } }),
    });
    const all = entry("b", { analysis: impactWith({ excavation_in_high_risk_m2: { min: 15_000, max: 15_000 } }) });

    const comparison = buildComparison([none, all]);

    expect(cells(comparison, "impact", "highArea")[0]).toBe("‘높음’ 이상 구간이 없습니다.");
    expect(cells(comparison, "impact", "overlapRange")).toEqual(["‘높음’ 이상 구간이 없습니다.", "15,000㎡"]);
  });
});

describe("확인할 사항과 의견", () => {
  it("상태별로 항목 이름을 서버가 준 순서로 적는다", () => {
    const comparison = two();

    expect(cells(comparison, "checks", "may_apply")[0]).toBe("시험용 확인 사항 1 | 시험용 확인 사항 2");
    expect(cells(comparison, "checks", "not_indicated")[0]).toBe("시험용 확인 사항 3");
    expect(cells(comparison, "checks", "unknown")[0]).toBe("시험용 확인 사항 4");
  });

  it("해당 상태의 항목이 없는 구역은 '없음'이다", () => {
    const none = entry("a", { analysis: { checks: [] } });

    const comparison = buildComparison([none, entry("b")]);

    expect(cells(comparison, "checks", "unknown")).toEqual(["없음", "시험용 확인 사항 4"]);
  });

  it("법령 확인일은 결과 화면과 같은 말로 묶음 아래에 적는다", () => {
    const later = entry("b", { analysis: { law_checked_on: "2026-12-22" } });

    expect(two().groups.find((group) => group.key === "checks")!.hint).toBe("법령 확인일 2026. 12. 20.");
    expect(buildComparison([entry("a"), later]).groups.find((group) => group.key === "checks")!.hint).toBe(
      "법령 확인일 2026. 12. 20. · 2026. 12. 22.",
    );
  });

  it("의견은 분석한 비율의 문장이 있으면 먼저, 그다음 의견과 보충 설명이다", () => {
    const comparison = two();

    expect(cells(comparison, "opinion", "opinion")[0]).toBe(
      "그린 구역 가운데 97.4%를 분석했습니다. | 시험용 권고 문장입니다. | 시험용 권고 설명입니다.",
    );
  });

  it("절반을 분석하지 못했으면 결과 화면처럼 제목을 앞에 적고, 전부 분석했으면 비율 문장이 없다", () => {
    const part = entry("a", { analysis: zoneWith({ analyzed_area_m2: 20_000, excluded_area_m2: 32_340.5 }) });
    const whole = entry("b", { analysis: zoneWith({ excluded_area_m2: 0, outside_area_m2: 0 }) });

    expect(cells(buildComparison([part, whole]), "opinion", "opinion")).toEqual([
      "분석한 부분의 결과 | 그린 구역 가운데 38.2%를 분석했습니다. | 시험용 권고 문장입니다. | 시험용 권고 설명입니다.",
      "시험용 권고 문장입니다. | 시험용 권고 설명입니다.",
    ]);
  });

  it("참고 의견이며 법적 판단이 아니라고 적는다", () => {
    expect(two().groups.at(-1)!.hint).toBe("참고 의견이며 법적 판단이 아닙니다.");
  });
});

describe("표 위의 알림과 꼬리표", () => {
  it("조건과 주변 거리가 같고 면적이 비슷하면 알리지 않는다", () => {
    expect(two().notices).toEqual([]);
  });

  const differences: [string, EntryOptions][] = [
    ["개발 유형", { conditions: { development_type: "road" } }],
    ["건축면적", { conditions: { building_area_m2: 12_001 } }],
    ["비움과 0", { conditions: { infrastructure_area_m2: null } }],
    ["층수", { conditions: { floors_below: 3 } }],
    ["굴착 깊이", { conditions: { excavation_depth_m: 8.5 } }],
    ["주변 거리", { bufferM: 501 }],
  ];

  it.each(differences)("%s 차이가 있으면 조건을 맞추라고 알린다", (_, { conditions, bufferM }) => {
    const same = { infrastructure_area_m2: 0 };
    const comparison = buildComparison([
      entry("a", { conditions: same }),
      entry("b", { bufferM, conditions: { ...same, ...conditions } }),
    ]);

    expect(comparison.notices).toEqual([
      "주변 거리나 개발 조건이 서로 다릅니다. 같은 조건에서 비교하려면 조건을 맞추고 다시 분석하세요.",
    ]);
  });

  it("셋 가운데 하나만 달라도 알린다", () => {
    const comparison = buildComparison([entry("a"), entry("b"), entry("c", { bufferM: 300 })]);

    expect(comparison.notices).toHaveLength(1);
  });

  it("면적이 10배 넘게 차이 날 때만 알린다", () => {
    const areaNotice = "면적이 크게 달라 비율만으로 비교하기 어렵습니다. 면적과 함께 보세요.";
    const notices = (a: number, b: number) =>
      buildComparison([entry("a", { area: a }), entry("b", { area: b })]).notices;

    expect(notices(1_000.1, 10_001)).toEqual([]);
    expect(notices(10_001, 1_000.1)).toEqual([]);
    expect(notices(1_000.1, 10_001.1)).toEqual([areaNotice]);
    expect(notices(100_000, 9_999.9)).toEqual([areaNotice]);
    expect(notices(3_000.3, 30_003)).toEqual([]);
  });

  it("실제 자료가 아니면 결과 화면과 같은 꼬리표를 둔다", () => {
    const real = entry("a", { analysis: { analysis: { ...base.analysis, data_status: "real" } } });
    const experimental = entry("b", { analysis: { analysis: { ...base.analysis, data_status: "experimental" } } });

    expect(two().statusTags).toEqual(["시뮬레이션 데이터"]);
    expect(buildComparison([real, real]).statusTags).toEqual([]);
    expect(buildComparison([real, experimental]).statusTags).toEqual(["실험적 산출"]);
  });
});

describe("아래의 분석 정보", () => {
  it("분석 ID와 분석한 날짜를 적는다", () => {
    const comparison = two();

    expect(comparison.analysisId).toBe("R1-0000000000");
    expect(comparison.analyzedOn).toBe("2026. 12. 26.");
  });

  it("날짜가 다르면 구역 이름과 함께 적는다(한국 시간)", () => {
    const later = entry("나", { analysis: { analyzed_at: "2026-12-26T15:00:00Z" } });

    expect(buildComparison([entry("가"), later]).analyzedOn).toBe("가 2026. 12. 26., 나 2026. 12. 27.");
  });
});
