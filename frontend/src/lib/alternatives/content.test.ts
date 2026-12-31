import { describe, expect, it } from "vitest";
import type { AlternativeAnalysis } from "@/lib/api";
import { setLanguage } from "@/lib/i18n/language";
import { ALTERNATIVE_SERVER_TEXTS, makeAlternativeAnalysis } from "@/test-utils/api-fixtures";
import { buildTable, warningLine, type AlternativeTable, type TableCell, type TableColumn, type TableContext } from "./content";
import { digestOf } from "./digest";
import type { Alternative, Digest } from "./model";
import { alternative, analyzed, form, planZone } from "./testing";

const KO: TableContext = { language: "ko", heritageNames: null };

const column = (source: Alternative, baseline = false): TableColumn => ({
  id: source.id,
  name: source.name,
  zones: source.zones,
  buffer: source.buffer,
  result: source.result,
  baseline,
});

const single = (id: string) => alternative(id, { zones: [planZone(1)] });

/** 분석 응답의 일부를 바꾼 대안. 구역 이름은 `source`의 것이다. */
function withResult(source: Alternative, patch: (response: AlternativeAnalysis) => Partial<AlternativeAnalysis>) {
  const response = makeAlternativeAnalysis({}, { zoneNames: source.zones.map((zone) => zone.name) });
  return analyzed(source, patch(response));
}

const rowOf = (table: AlternativeTable, group: string, key: string) =>
  table.groups.find((item) => item.key === group)!.rows.find((item) => item.key === key)!;

const textsOf = (cell: TableCell) => (cell.kind === "text" ? cell.lines.map((line) => line.text) : cell.kind);
const diffOf = (cell: TableCell) => (cell.kind === "text" ? cell.diff : undefined);

describe("비교표의 줄", () => {
  it("묶음과 줄의 순서가 정한 대로다", () => {
    const table = buildTable([column(analyzed(alternative("A")), true)], KO);
    expect(table.groups.map((group) => [group.heading, group.rows.map((row) => row.label)])).toEqual([
      ["규모와 조건", ["구역", "개발 유형", "주변 거리", "합친 면적", "구역 면적의 합과 겹친 면적", "분석한 비율"]],
      [
        "위험도",
        [
          "등급별 면적 비율",
          "‘높음’ 이상 비율",
          "‘높음’ 이상 구간",
          "평균",
          "최고",
          "구역마다 ‘높음’ 이상 비율",
          "고분·묘 위험도",
          "불교유산 위험도",
          "성곽·관아 위험도",
          "생활·생산·기타 위험도",
        ],
      ],
      ["데이터 신뢰도", ["등급별 면적 비율", "평균", "가장 낮은 값"]],
      ["예측 불확실성", ["등급별 면적 비율", "평균", "가장 높은 값"]],
      ["유산", ["겹치는 지정·보호구역", "주변의 지정·보호구역(겹치는 것 제외)", "가장 가까운 유산까지 거리"]],
      ["개발 영향", ["굴착 예상 면적", "굴착 예상 부피", "겹쳐 굴착될 수 있는 범위"]],
      ["확인할 사항", ["해당할 수 있음", "지금 자료로는 해당하지 않음", "확인 필요"]],
      ["의견", ["가장 조심스러운 구역의 의견"]],
      ["주의", ["살펴볼 점"]],
    ]);
  });

  it("좁은 화면에서 값을 이름 옆에 두는 줄은 수 하나인 줄뿐이다", () => {
    const table = buildTable([column(analyzed(alternative("A")), true)], KO);
    const figures = table.groups.flatMap((group) =>
      group.rows.filter((row) => row.figure).map((row) => `${group.key}.${row.key}`),
    );
    // 구역, 개발 유형, 유산, 확인할 사항, 의견, 살펴볼 점, 그리고 수가 둘인 줄(유형별 위험도 등)은 들지 않는다.
    expect(figures).toEqual([
      "size.buffer",
      "size.area",
      "size.analyzedShare",
      "risk.highShare",
      "risk.highArea",
      "risk.mean",
      "risk.max",
      "confidence.mean",
      "confidence.lowest",
      "uncertainty.mean",
      "uncertainty.highest",
      "impact.excavation",
      "impact.volume",
    ]);
  });

  it("겹친 면적 줄, 구역별 비율 줄, 주의 묶음은 해당하는 대안이 있을 때만 있다", () => {
    const plain = withResult(single("A"), () => ({ warnings: [] }));
    const table = buildTable([column(plain, true)], KO);
    const keys = (group: string) => table.groups.find((item) => item.key === group)!.rows.map((row) => row.key);
    expect(keys("size")).not.toContain("sumOverlap");
    expect(keys("risk")).not.toContain("zoneHighShare");
    expect(table.groups.map((group) => group.key)).not.toContain("warnings");

    // 구역이 둘인 대안이 하나라도 있으면 모든 열에 줄이 생긴다.
    const both = buildTable([column(plain, true), column(analyzed(alternative("B")))], KO);
    expect(textsOf(rowOf(both, "size", "sumOverlap").cells[0]!)).toEqual(["합 103,340㎡", "겹침 0㎡"]);
    expect(textsOf(rowOf(both, "size", "sumOverlap").cells[1]!)).toEqual(["합 105,340㎡", "겹침 2,000㎡"]);
    expect(textsOf(rowOf(both, "risk", "zoneHighShare").cells[0]!)).toEqual(["시험 구역 1 41.1%"]);
    expect(textsOf(rowOf(both, "risk", "zoneHighShare").cells[1]!)).toEqual(["시험 구역 1 41.1%", "시험 구역 2 20.0%"]);
    expect(both.groups.map((group) => group.key)).toContain("warnings");
    expect(textsOf(rowOf(both, "warnings", "warnings").cells[0]!)).toEqual(["없음"]);
  });

  it("결과가 없는 열은 구역·개발 유형·주변 거리만 지금 입력으로 채운다", () => {
    const zones = [planZone(1), planZone(2, { form: form({ developmentType: "" }) })];
    const table = buildTable([column(alternative("A", { zones, buffer: "1000" }), true)], KO);
    expect(textsOf(rowOf(table, "size", "zones").cells[0]!)).toEqual(["시험 구역 1", "시험 구역 2"]);
    expect(textsOf(rowOf(table, "size", "developmentType").cells[0]!)).toEqual([
      "시험 구역 1: 주택",
      "시험 구역 2: 고르지 않음",
    ]);
    expect(textsOf(rowOf(table, "size", "buffer").cells[0]!)).toEqual(["1,000m"]);
    for (const [group, key] of [
      ["size", "area"],
      ["size", "analyzedShare"],
      ["risk", "classes"],
      ["risk", "mean"],
      ["heritage", "overlaps"],
      ["checks", "may_apply"],
      ["opinion", "opinion"],
    ] as const) {
      expect(rowOf(table, group, key).cells[0], `${group}.${key}`).toEqual({ kind: "empty" });
    }
    expect(table.groups.find((group) => group.key === "checks")!.hint).toBeNull();
    // 주변 거리가 틀리면 그 칸도 비운다.
    const wrong = buildTable([column(alternative("A", { buffer: "5" }), true)], KO);
    expect(rowOf(wrong, "size", "buffer").cells[0]).toEqual({ kind: "empty" });
  });

  it("값은 화면의 버림·반올림으로 적고 거리와 면적의 단위를 바꾸지 않는다", () => {
    const table = buildTable([column(analyzed(alternative("A")), true)], KO);
    const first = (group: string, key: string) => textsOf(rowOf(table, group, key).cells[0]!);
    expect(first("size", "area")).toEqual(["103,340㎡"]);
    expect(first("size", "analyzedShare")).toEqual(["98.7%"]);
    expect(first("size", "buffer")).toEqual(["500m"]);
    expect(first("risk", "highArea")).toEqual(["42,000㎡"]);
    expect(first("risk", "type-tomb")).toEqual(["평균 45.2 · 최고 80.1"]);
    expect(first("heritage", "overlaps")).toEqual(["1개", "시험용 유산 1(지정구역)"]);
    expect(first("heritage", "nearby")).toEqual(["주변 500m 안 1개"]);
    expect(first("heritage", "nearest")).toEqual(["구역과 겹칩니다"]);
    expect(first("impact", "excavation")).toEqual(["30,000㎡"]);
    expect(first("impact", "volume")).toEqual(["240,000㎥"]);
    expect(first("impact", "overlapRange")).toEqual(["0㎡–30,000㎡"]);
    expect(first("opinion", "opinion")).toEqual([
      "계획을 확정하기 전에 관할 기관과 먼저 협의하는 것이 좋겠습니다.",
      "해당 구역: 시험 구역 1",
    ]);
    expect(rowOf(table, "risk", "classes").cells[0]).toMatchObject({
      kind: "shares",
      metric: "risk",
      label: "대안 A 위험도 등급별 면적 비율",
      shares: expect.arrayContaining([expect.objectContaining({ level: 4, label: "높음" })]),
    });
    expect(table.groups.find((group) => group.key === "checks")!.hint).toBe("법령 확인일 2026. 12. 20.");
  });

  it("없는 것과 빠진 것을 말로 적는다", () => {
    const empty = withResult(alternative("A"), (response) => ({
      heritage: { overlaps: [], nearby: [], nearest: null },
      impact: {
        ...response.impact,
        high_risk_area_m2: 0,
        excavation_volume_m3: null,
        zones_assumed: 1,
        zones_without_depth: 2,
      },
    }));
    const table = buildTable([column(empty, true)], KO);
    const first = (group: string, key: string) => textsOf(rowOf(table, group, key).cells[0]!);
    expect(first("risk", "highArea")).toEqual(["‘높음’ 이상 구간이 없습니다."]);
    expect(first("impact", "overlapRange")).toEqual(["‘높음’ 이상 구간이 없습니다."]);
    expect(first("impact", "excavation")).toEqual(["30,000㎡", "구역 1개는 굴착 면적을 적지 않아 육지 전체로 보았습니다"]);
    expect(first("impact", "volume")).toEqual(["깊이를 적지 않음"]);
    expect(first("heritage", "overlaps")).toEqual(["겹치는 지정·보호구역이 없습니다."]);
    expect(first("heritage", "nearby")).toEqual(["주변 500m 안에 더 있는 지정·보호구역이 없습니다."]);
    expect(first("heritage", "nearest")).toEqual(["지정·보호구역 자료가 없어 알 수 없습니다."]);
    // 수 하나인 줄이라도 수 대신 문장이면 좁은 화면에서 이름 아래에 두도록 표시한다.
    const isSentence = (group: string, key: string) => {
      const cell = rowOf(table, group, key).cells[0]!;
      return cell.kind === "text" && cell.sentence === true;
    };
    expect([isSentence("risk", "highArea"), isSentence("impact", "volume")]).toEqual([true, true]);
    expect([isSentence("risk", "mean"), isSentence("impact", "excavation")]).toEqual([false, false]);

    const partly = withResult(alternative("A"), (r) => ({ impact: { ...r.impact, zones_without_depth: 1 } }));
    expect(textsOf(rowOf(buildTable([column(partly, true)], KO), "impact", "volume").cells[0]!)).toEqual([
      "240,000㎥",
      "깊이를 적지 않은 구역 1개는 빠짐",
    ]);
  });
});

describe("기준안과의 차이", () => {
  const base = withResult(alternative("A"), (response) => ({
    alternative: { ...response.alternative, area_m2: 103_340.9 },
    inside: { ...response.inside, risk: { ...response.inside.risk, mean: 58.04, max: 90 } },
  }));
  const other = withResult(alternative("B"), (response) => ({
    alternative: { ...response.alternative, area_m2: 103_341.1 },
    inside: { ...response.inside, risk: { ...response.inside.risk, mean: 57.96, max: 90.04 } },
    heritage: { ...response.heritage, overlaps: [] },
    impact: { ...response.impact, high_risk_area_m2: 0, excavation_volume_m3: 250_000.9 },
  }));
  const diffs = (table: AlternativeTable, group: string, key: string) => rowOf(table, group, key).cells.map(diffOf);

  it("화면에 적은 수끼리 뺀다. 기준안 열에는 적지 않는다", () => {
    const table = buildTable([column(base, true), column(other)], KO);
    // 103,340.9와 103,341.1의 차이는 0.2㎡지만 화면의 103,340㎡와 103,341㎡는 1㎡ 다르다.
    expect(diffs(table, "size", "area")).toEqual([null, "+1㎡"]);
    // 58.04 → 58.0, 57.96 → 57.9
    expect(diffs(table, "risk", "mean")).toEqual([null, "−0.1점"]);
    expect(diffs(table, "risk", "max")).toEqual([null, "기준안과 같음"]);
    expect(diffs(table, "size", "buffer")).toEqual([null, "기준안과 같음"]);
    expect(diffs(table, "risk", "highArea")).toEqual([null, "−42,000㎡"]);
    expect(diffs(table, "heritage", "overlaps")).toEqual([null, "−1개"]);
    expect(diffs(table, "heritage", "nearest")).toEqual([null, "기준안과 같음"]);
    expect(diffs(table, "impact", "volume")).toEqual([null, "+10,000㎥"]);
    expect(diffs(table, "size", "analyzedShare")).toEqual([null, "기준안과 같음"]);
    // 수 하나가 아닌 줄에는 차이가 없다.
    for (const [group, key] of [
      ["size", "developmentType"],
      ["risk", "type-tomb"],
      ["risk", "zoneHighShare"],
      ["impact", "overlapRange"],
    ] as const) {
      expect(diffs(table, group, key), `${group}.${key}`).toEqual([null, null]);
    }
  });

  it("분석 ID가 다르거나 결과가 없으면 차이를 적지 않는다", () => {
    const older = analyzed(alternative("C"), {
      analysis: { ...makeAlternativeAnalysis().analysis, analysis_id: "R1-ffffffffff" },
    });
    const mixed = buildTable([column(base, true), column(older), column(alternative("D"))], KO);
    expect(diffs(mixed, "size", "area")).toEqual([null, null, undefined]);
    expect(diffs(mixed, "size", "buffer")).toEqual([null, null, null]);
    const noBase = buildTable([column(alternative("A"), true), column(other)], KO);
    expect(diffs(noBase, "size", "area")).toEqual([undefined, null]);
  });

  it("영어는 pp와 pts를 쓴다", () => {
    setLanguage("en");
    const table = buildTable([column(base, true), column(other)], { language: "en", heritageNames: null });
    expect(diffs(table, "risk", "mean")).toEqual([null, "−0.1 pts"]);
    expect(diffs(table, "size", "area")).toEqual([null, "+1 m²"]);
    const shares = withResult(alternative("C"), (response) => ({
      inside: {
        ...response.inside,
        risk: {
          ...response.inside.risk,
          classes: response.inside.risk.classes.map((item) => ({
            ...item,
            percent: item.level === 5 ? item.percent + 1.5 : item.level === 1 ? item.percent - 1.5 : item.percent,
          })),
        },
      },
    }));
    const changed = buildTable([column(base, true), column(shares)], { language: "en", heritageNames: null });
    expect(diffs(changed, "risk", "highShare")).toEqual([null, "+1.5 pp"]);
  });
});

describe("알림", () => {
  const sized = (id: string, area: number, buffer = "500") =>
    withResult(alternative(id, { buffer }), (r) => ({ alternative: { ...r.alternative, area_m2: area } }));
  const notices = (...alternatives: Alternative[]) =>
    buildTable(
      alternatives.map((item, index) => column(item, index === 0)),
      KO,
    ).notices;

  it("면적이 10배 넘게 다르면, 주변 거리가 다르면 알린다", () => {
    expect(notices(sized("A", 1000.1), sized("B", 10_001))).toEqual([]);
    expect(notices(sized("A", 1000.1), sized("B", 10_001.1))).toEqual([
      "대안의 면적이 크게 달라 비율만으로 비교하기 어렵습니다. 면적과 함께 보세요.",
    ]);
    expect(notices(sized("A", 5000), sized("B", 5000, "700"))).toEqual([
      "주변 거리가 서로 달라 주변의 값은 나란히 보기 어렵습니다.",
    ]);
    // 비운 것과 500은 같다.
    expect(notices(sized("A", 5000, ""), sized("B", 5000))).toEqual([]);
  });
});

describe("서버의 글과 같은 사전", () => {
  const digest = (patch: Partial<Digest>): Digest => ({
    ...digestOf(makeAlternativeAnalysis(), "ko"),
    area: 10_000,
    analyzedArea: 7429.5,
    excludedArea: 1340.5,
    outsideArea: 2500.7,
    overlapArea: 2000.9,
    ...patch,
  });
  const line = (code: string, source: Digest) => warningLine({ code, message: "서버의 글" }, source);
  const without = (count: number) => digest({ impact: { ...digest({}).impact, zonesWithoutDepth: count } });

  it.each(["ko", "en"] as const)("주의 문장(%s): 구역 하나와 여럿의 말, 겹침, 깊이, 99.9% 초과", (language) => {
    setLanguage(language);
    const texts = ALTERNATIVE_SERVER_TEXTS[language];
    for (const [count, words] of [
      [1, texts.single],
      [2, texts.several],
    ] as const) {
      const source = digest({ zoneCount: count });
      expect(line("zone_smaller_than_cell", source).text).toBe(words.smaller);
      expect(line("zone_partly_water", source).text).toBe(words.water);
      expect(line("zone_partly_outside", source).text).toBe(words.outside);
      expect(line("far_from_known_sites", source).text).toBe(words.far);
      // 분석한 땅이 거의 없으면 "100.0%가 밖"이라고 쓰지 않는다.
      const almost = digest({ zoneCount: count, area: 1_000_000, analyzedArea: 0.1, excludedArea: 0 });
      expect(line("zone_partly_outside", almost).text).toBe(words.almostOutside);
    }
    expect(line("zones_overlap", digest({})).text).toBe(texts.overlap);
    expect(line("depth_missing", without(1)).text).toBe(texts.depth[0]);
    expect(line("depth_missing", without(2)).text).toBe(texts.depth[1]);
  });

  it("모르는 주의 종류는 서버의 글을 그 언어로 적는다", () => {
    expect(line("new_code", digest({ language: "en" }))).toEqual({ text: "서버의 글", lang: "en" });
  });

  it.each(["ko", "en"] as const)("의견, 확인할 사항, 유형 이름(%s)", (language) => {
    setLanguage(language);
    const texts = ALTERNATIVE_SERVER_TEXTS[language];
    const context = { language, heritageNames: null };
    for (const [key, sentence] of Object.entries(texts.opinions)) {
      const source = analyzed(alternative("A"), { opinion: { key, text: "?", zone_indexes: [1] } });
      const cell = rowOf(buildTable([column(source, true)], context), "opinion", "opinion").cells[0]!;
      expect(textsOf(cell)[0], key).toBe(sentence);
      expect(textsOf(cell)[1]).toContain("시험 구역 2");
    }
    const table = buildTable([column(analyzed(alternative("A")), true)], context);
    const titles = ["may_apply", "not_indicated", "unknown"].flatMap((status) =>
      textsOf(rowOf(table, "checks", status).cells[0]!),
    );
    expect(titles).toEqual(Object.values(texts.checks));
    for (const [key, name] of Object.entries(texts.types)) {
      expect(rowOf(table, "risk", `type-${key}`).label).toContain(name);
    }
  });

  it("모르는 열쇠는 서버의 글을 쓴다", () => {
    const source = analyzed(alternative("A"), {
      opinion: { key: "new_opinion", text: "새 의견", zone_indexes: [0] },
      checks: [{ key: "new_check", status: "unknown", title: "새 확인", detail: "-", laws: [] }],
    });
    const table = buildTable([column(source, true)], KO);
    expect(rowOf(table, "opinion", "opinion").cells[0]).toMatchObject({ lines: [{ text: "새 의견", lang: "ko" }, {}] });
    expect(textsOf(rowOf(table, "checks", "unknown").cells[0]!)).toEqual(["새 확인"]);
    expect(textsOf(rowOf(table, "checks", "may_apply").cells[0]!)).toEqual(["없음"]);
  });
});

describe("유산 이름", () => {
  it("영어 화면은 코드로 영어 이름을 찾고, 없으면 한국어 이름에 언어를 적는다", () => {
    const source = analyzed(alternative("A"), {}, { language: "en" });
    setLanguage("en");
    const code = source.result!.digest.heritage.overlaps[0]!.code;
    const found = buildTable([column(source, true)], { language: "en", heritageNames: { [code]: "Test tomb" } });
    expect(textsOf(rowOf(found, "heritage", "overlaps").cells[0]!)).toEqual(["1 area", "Test tomb (Designated area)"]);
    expect(found.hasHeritageNames).toBe(true);
    const missing = buildTable([column(source, true)], { language: "en", heritageNames: {} });
    expect(rowOf(missing, "heritage", "overlaps").cells[0]).toMatchObject({
      lines: [{ text: "1 area" }, { text: "시험용 유산 1 (Designated area)", lang: "ko" }],
    });
    expect(buildTable([column(alternative("A"), true)], KO).hasHeritageNames).toBe(false);
  });
});
