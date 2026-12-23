import { describe, expect, it } from "vitest";
import type { Meta, Validation, ZoneAnalysis } from "@/lib/api";
import { analyzedShare } from "@/lib/zone/analyzed-share";
import { DATA_STATUS_LABELS, DEVELOPMENT_TYPE_LABELS } from "@/lib/zone/messages.ko";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { SQUARE } from "@/lib/zone/testing";
import { makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import {
  analysisRows,
  classRows,
  comparisonView,
  conditionRows,
  documentTitle,
  heritageView,
  impactView,
  isPreviousAnalysis,
  koreaDateStamp,
  lawCheckedText,
  metricViews,
  opinionView,
  runningLine,
  sourceEntries,
  targetRows,
  typeRows,
  validationSentences,
} from "./content";
import { reportMessages } from "./messages.ko";

type Zone = ZoneAnalysis["zone"];
type Impact = ZoneAnalysis["impact"];

const zoneWith = (overrides: Partial<Zone>): ZoneAnalysis =>
  makeZoneAnalysis({ zone: { ...makeZoneAnalysis().zone, ...overrides } });

const impactWith = (overrides: Partial<Impact>): Impact => ({ ...makeZoneAnalysis().impact, ...overrides });

const validationWith = (overrides: Partial<Validation>): Validation => ({ ...makeMeta().validation!, ...overrides });

function reportInput(analysis: ZoneAnalysis = makeZoneAnalysis()): ZoneReportInput {
  return {
    zone: { name: "지금 이름", geometry: SQUARE },
    request: { name: "보낸 이름", geometry: SQUARE, conditions: { development_type: "housing" } },
    analysis,
  };
}

const value = (rows: readonly (readonly [string, string])[], label: string) =>
  rows.find(([name]) => name === label)?.[1];

describe("문서 제목과 날짜", () => {
  it("만든 날짜를 한국 시간으로 적는다", () => {
    expect(koreaDateStamp("2026-12-22T14:59:00Z")).toBe("2026-12-22");
    expect(koreaDateStamp("2026-12-22T15:00:00Z")).toBe("2026-12-23");
    expect(koreaDateStamp("2026-01-04T20:00:00Z")).toBe("2026-01-05");
  });

  it("문서 이름과 만든 날짜만 담아 구역 이름과 위치가 남지 않는다", () => {
    const title = documentTitle("2026-12-22T05:00:00Z");

    expect(title).toBe("문화유산 사전 검토 보고서(초안) 2026-12-22");
  });

  it("날짜가 아니면 예외를 낸다", () => {
    expect(() => koreaDateStamp("어제")).toThrow(RangeError);
  });
});

describe("쪽마다 나오는 줄", () => {
  it("문서 이름과 참고 자료 표시를 담는다", () => {
    expect(runningLine("real")).toBe("문화유산 사전 검토 보고서(초안) · 참고 자료, 법적 효력 없음");
  });

  it.each(["simulated", "experimental", "unknown"] as const)("자료 상태가 %s면 상태 이름을 붙인다", (status) => {
    expect(runningLine(status)).toContain(DATA_STATUS_LABELS[status]);
  });

  it("시뮬레이션 자료는 '시뮬레이션'이라고 알린다", () => {
    expect(runningLine("simulated")).toMatch(/시뮬레이션/);
  });
});

describe("이전 분석으로 만든 보고서", () => {
  it("분석 ID가 지금 서버와 다를 때만 그렇다", () => {
    const meta = makeMeta();
    const other: Meta = { ...meta, analysis: { ...meta.analysis, analysis_id: "R1-ffffffffff" } };

    expect(isPreviousAnalysis(makeZoneAnalysis(), meta)).toBe(false);
    expect(isPreviousAnalysis(makeZoneAnalysis(), other)).toBe(true);
  });
});

describe("대상 구역", () => {
  it("지금 이름, 중심 좌표, 면적, 분석한 면적과 비율을 적는다", () => {
    const rows = targetRows(reportInput());

    expect(rows).toEqual([
      ["이름", "지금 이름"],
      ["중심 좌표", "경도 129.30100, 위도 35.90100"],
      ["면적", "52,340㎡"],
      ["둘레", "980m"],
      ["분석한 면적", "51,000㎡"],
      ["분석한 비율", "97.4%"],
      ["수면(분석 안 함)", "1,340㎡"],
      ["경주시 밖", "없음"],
    ]);
  });

  it("분석한 비율은 구역 화면과 같은 함수의 값이다", () => {
    const analysis = zoneWith({ area_m2: 100_000, analyzed_area_m2: 40_000, excluded_area_m2: 0, outside_area_m2: 60_000 });

    expect(value(targetRows(reportInput(analysis)), "분석한 비율")).toBe(analyzedShare(analysis.zone).percent);
    expect(value(targetRows(reportInput(analysis)), "분석한 비율")).toBe("40.0%");
  });

  it("전부 분석했으면 100%다", () => {
    const analysis = zoneWith({ area_m2: 51_000, analyzed_area_m2: 51_000, excluded_area_m2: 0, outside_area_m2: 0 });

    expect(value(targetRows(reportInput(analysis)), "분석한 비율")).toBe("100%");
    expect(value(targetRows(reportInput(analysis)), "수면(분석 안 함)")).toBe("없음");
  });
});

describe("요약 의견", () => {
  it("분석한 것이 절반이 안 되면 제목이 '분석한 부분의 결과'이고 비율을 문장으로 알린다", () => {
    const analysis = zoneWith({ area_m2: 100_000, analyzed_area_m2: 40_000, excluded_area_m2: 0, outside_area_m2: 60_000 });

    const view = opinionView(analysis);

    expect(view.heading).toBe("분석한 부분의 결과");
    expect(view.shareSentence).toBe(analyzedShare(analysis.zone).sentence);
    expect(view.text).toBe(analysis.recommendation.text);
    expect(view.notes).toEqual(analysis.recommendation.notes);
  });

  it("절반 이상이면 제목은 그대로다", () => {
    const view = opinionView(makeZoneAnalysis());

    expect(view.heading).toBe(reportMessages.recommendation.title);
    expect(view.shareSentence).toBe(analyzedShare(makeZoneAnalysis().zone).sentence);
  });
});

describe("등급별 면적", () => {
  it("등급 이름, 면적, 비율을 글자로 만든다", () => {
    const rows = classRows(makeZoneAnalysis().inside.risk.classes);

    expect(rows).toHaveLength(5);
    expect(rows[1]).toEqual({ level: 2, label: "낮음", area: "10,000㎡", percent: "19.6%" });
    expect(rows[0]).toEqual({ level: 1, label: "매우 낮음", area: "0㎡", percent: "0.0%" });
  });
});

describe("지표별 값", () => {
  it("위험도, 신뢰도, 불확실성을 따로 만들고 위험도에는 환경 유사도를 곁들인다", () => {
    const [risk, confidence, uncertainty] = metricViews(makeZoneAnalysis().inside);

    expect([risk?.metric, confidence?.metric, uncertainty?.metric]).toEqual(["risk", "confidence", "uncertainty"]);
    expect(risk?.rows).toEqual([["평균", "71.2"], ["최고", "93.4"]]);
    expect(risk?.environment).toBe("환경 유사도(지형 조건만) 평균 62.0 · 최고 88.1");
    expect(confidence?.rows).toEqual([["평균", "58.0"], ["가장 낮은 값", "51.0"]]);
    expect(uncertainty?.rows).toEqual([["평균", "14.0"], ["가장 높은 값", "22.0"]]);
    expect(confidence?.environment).toBeNull();
  });
});

describe("주변과 비교", () => {
  it("구역 안과 주변의 값을 나란히 만든다", () => {
    const analysis = makeZoneAnalysis();

    const view = comparisonView(analysis.inside, analysis.surroundings);

    expect(view.heading).toBe("주변 500m와 비교");
    expect(view.around).toBe("주변 500m");
    expect(view.data?.area).toBe("1.02㎢");
    expect(view.data?.rows[0]).toEqual(["위험도 평균", "71.2", "71.2"]);
    expect(view.data?.rows).toHaveLength(7);
    expect(view.data?.bars.map((bar) => [bar.metric, bar.inside.label, bar.around.label])).toEqual([
      ["risk", "구역 안 위험도", "주변 500m 위험도"],
      ["confidence", "구역 안 신뢰도", "주변 500m 신뢰도"],
      ["uncertainty", "구역 안 불확실성", "주변 500m 불확실성"],
    ]);
  });

  it("둘레에 분석할 육지가 없으면 값이 없다", () => {
    const analysis = makeZoneAnalysis();
    const empty = {
      buffer_m: 300,
      area_m2: 0,
      risk: null,
      environment: null,
      types: null,
      confidence: null,
      uncertainty: null,
    };

    const view = comparisonView(analysis.inside, empty);

    expect(view.heading).toBe("주변 300m와 비교");
    expect(view.data).toBeNull();
  });
});

describe("유형별 결과", () => {
  it("유형마다 평균과 최고를 적는다", () => {
    expect(typeRows(makeZoneAnalysis().inside.types)[0]).toEqual(["고분·묘", "45.2", "80.1"]);
    expect(typeRows(makeZoneAnalysis().inside.types)).toHaveLength(4);
  });
});

describe("지정유산", () => {
  it("겹침, 주변, 가장 가까운 것을 종목·구분·유형·시대와 함께 적는다", () => {
    const view = heritageView(makeZoneAnalysis());

    expect(view.distance).toBe("500m");
    expect(view.overlaps).toEqual([
      { key: "00000000000000001-designated", name: "시험용 유산 1", facts: "사적 · 지정구역 · 고분·묘 · 신라", measure: "겹친 면적 120㎡" },
    ]);
    expect(view.nearby[0]?.measure).toBe("230m");
    expect(view.nearest?.measure).toBe("구역과 겹칩니다");
  });

  it("주변은 가까운 순서이고, 유형과 시대가 없으면 빼거나 알린다", () => {
    const base = { designation: "천연기념물", zone: "protection" as const, type: null, era: null };
    const analysis = makeZoneAnalysis({
      heritage: {
        overlaps: [],
        nearby: [
          { ...base, code: "b", name: "시험용 유산 B", distance_m: 1500 },
          { ...base, code: "a", name: "시험용 유산 A", distance_m: 20 },
        ],
        nearest: null,
      },
    });

    const view = heritageView(analysis);

    expect(view.nearby.map((item) => [item.name, item.measure])).toEqual([
      ["시험용 유산 A", "20m"],
      ["시험용 유산 B", "1.5km"],
    ]);
    expect(view.nearby[0]?.facts).toBe("천연기념물 · 보호구역 · 시대 자료 없음");
    expect(view.nearest).toBeNull();
    expect(view.overlaps).toEqual([]);
  });
});

describe("개발 조건", () => {
  it("입력한 여섯 조건과 주변 거리를 모두 적는다", () => {
    const rows = conditionRows(makeZoneAnalysis().impact.conditions, 500);

    expect(rows).toEqual([
      ["개발 유형", DEVELOPMENT_TYPE_LABELS.housing],
      ["건축면적", "12,000㎡"],
      ["도로·기반시설 면적", "3,000㎡"],
      ["지상 층수", "15층"],
      ["지하 층수", "2층"],
      ["굴착 깊이", "8m"],
      ["주변 거리", "500m"],
    ]);
  });

  it("비운 조건은 '입력하지 않음'이고 0은 0으로, 깊이는 입력한 대로 적는다", () => {
    const rows = conditionRows(
      {
        development_type: "road",
        building_area_m2: 0,
        infrastructure_area_m2: null,
        floors_above: 0,
        floors_below: null,
        excavation_depth_m: 2.5,
      },
      1000,
    );

    expect(value(rows, "건축면적")).toBe("0㎡");
    expect(value(rows, "도로·기반시설 면적")).toBe("입력하지 않음");
    expect(value(rows, "지상 층수")).toBe("0층");
    expect(value(rows, "지하 층수")).toBe("입력하지 않음");
    expect(value(rows, "굴착 깊이")).toBe("2.5m");
    expect(value(rows, "주변 거리")).toBe("1.0km");
  });
});

describe("영향", () => {
  it("굴착 면적과 부피, '높음' 이상 구간과 겹칠 수 있는 범위를 적는다", () => {
    const view = impactView(makeZoneAnalysis().impact);

    expect(view.rows).toEqual([
      ["굴착 예상 면적", "15,000㎡"],
      ["굴착 예상 부피", "120,000㎥"],
      ["‘높음’ 이상 구간", "21,000㎡"],
      ["겹쳐 굴착될 수 있는 범위", "0㎡–15,000㎡"],
    ]);
    expect(view.notes).toEqual(["배치를 조정하면 ‘높음’ 이상 구간을 피할 수 있습니다(면적만 비교)."]);
  });

  it("부피가 없으면 빼고, 가정한 굴착 면적과 피하기 어려움을 알린다", () => {
    const view = impactView(
      impactWith({
        excavation_area_assumed: true,
        excavation_volume_m3: null,
        excavation_in_high_risk_m2: { min: 7000, max: 7000 },
        avoidable_by_layout: false,
      }),
    );

    expect(view.rows.map(([label]) => label)).toEqual(["굴착 예상 면적", "‘높음’ 이상 구간", "겹쳐 굴착될 수 있는 범위"]);
    expect(value(view.rows, "겹쳐 굴착될 수 있는 범위")).toBe("7,000㎡");
    expect(view.notes).toEqual([
      "분석한 육지 전체를 굴착한다고 가정",
      "‘높음’ 이상 구간을 모두 피하기는 어렵습니다(면적만 비교).",
    ]);
  });

  it("'높음' 이상 구간이 없으면 범위를 비우고 그렇게 알린다", () => {
    const view = impactView(impactWith({ high_risk_area_m2: 0, excavation_in_high_risk_m2: { min: 0, max: 0 }, avoidable_by_layout: null }));

    expect(view.rows.map(([label]) => label)).toEqual(["굴착 예상 면적", "굴착 예상 부피"]);
    expect(view.notes).toEqual(["‘높음’ 이상 구간이 없습니다."]);
  });
});

describe("자료와 출처", () => {
  it("필수 고지 문구는 분석 정보의 원문 그대로다", () => {
    const meta = makeMeta({
      sources: [
        { dataset_id: "test_dem", title: "시험용 표고", attribution: ["© 시험 기관 2026. 원문 그대로 (CC BY 4.0).", "둘째 줄: \"따옴표\" & 기호"], retrieved_at: "2026-12-20T07:00:00Z" },
      ],
    });

    const [first] = sourceEntries(["test_dem"], meta.sources);

    expect(first?.attribution).toEqual(meta.sources[0]?.attribution);
    expect(first).toEqual({ id: "test_dem", title: "시험용 표고", attribution: meta.sources[0]?.attribution, retrieved: "수집 2026. 12. 20." });
  });

  it("카탈로그에 없는 자료와 수집 기록이 없는 자료를 알린다", () => {
    const entries = sourceEntries(["test_other", "nowhere"], makeMeta().sources);

    expect(entries).toEqual([
      { id: "test_other", title: "시험용 자료", attribution: [], retrieved: "수집 기록 없음" },
      { id: "nowhere", title: "이름을 알 수 없는 자료 (nowhere)", attribution: [], retrieved: null },
    ]);
  });
});

describe("검증 요약", () => {
  it("방법 두 문장, 90% 범위를 붙인 상위 15%와 무작위와 근접도만 쓴 결과, 5km 결과를 쓴다", () => {
    const sentences = validationSentences(makeMeta().validation!);

    expect(sentences).toHaveLength(6);
    expect(sentences[0]).toContain("시험용 검증 방법");
    expect(sentences[2]).toBe("점수 상위 15% 면적에 숨긴 유산이 들어온 비율은 50.0%(90% 범위 40.0–60.0%)입니다.");
    expect(sentences[3]).toBe("무작위로 고르면 15.0%입니다.");
    expect(sentences[4]).toBe("근접도(알려진 유산과의 거리)만 쓰면 46.0%(90% 범위 36.0–56.0%)입니다.");
    expect(sentences[5]).toBe("알려진 유산이 5km 안에 없으면 상위 15% 면적에 들어온 비율은 50.0%(90% 범위 40.0–60.0%)입니다.");
  });

  it("근접도만 쓴 결과의 비율이나 범위가 없으면 그 문장을 뺀다", () => {
    const base = makeMeta().validation!;
    const withoutProximity = (captured: Validation["captured"] | null) =>
      validationWith({
        comparisons:
          captured === null
            ? base.comparisons.filter((item) => item.key !== "proximity_only")
            : base.comparisons.map((item) => (item.key === "proximity_only" ? { ...item, captured } : item)),
      });
    const cases = [
      withoutProximity(null),
      withoutProximity([{ area_percent: 5, site_percent: 28, low: 18, high: 38 }]),
      withoutProximity([{ area_percent: 15, site_percent: null, low: null, high: null }]),
      withoutProximity([{ area_percent: 15, site_percent: 46, low: 36, high: null }]),
    ];

    for (const validation of cases) {
      const sentences = validationSentences(validation);
      expect(sentences).toHaveLength(5);
      expect(sentences.join(" ")).not.toContain("근접도(");
    }
  });

  it("5km 결과가 무작위보다 낮으면 그렇게 쓴다", () => {
    const base = makeMeta().validation!;
    const validation = validationWith({
      by_distance: base.by_distance.map((entry) =>
        entry.buffer_m === 5000 ? { ...entry, full: [{ area_percent: 15, site_percent: 4.4, low: 2, high: 8 }] } : entry,
      ),
    });

    expect(validationSentences(validation).at(-1)).toBe(
      "알려진 유산이 5km 안에 없으면 상위 15% 면적에 들어온 비율은 4.4%(90% 범위 2.0–8.0%)로, 무작위(15.0%)보다 낮습니다.",
    );
  });

  it("값이나 범위가 없으면 비율만 적지 않고 계산하지 못했다고 쓴다", () => {
    const empty = { area_percent: 15, site_percent: null, low: null, high: null };
    const base = makeMeta().validation!;
    const validation = validationWith({
      captured: [{ area_percent: 15, site_percent: 40, low: null, high: null }],
      by_distance: base.by_distance.map((entry) => ({ ...entry, full: [empty] })),
    });

    const sentences = validationSentences(validation);

    expect(sentences[2]).toBe("점수 상위 15% 면적에 숨긴 유산이 들어온 비율은 계산하지 못했습니다.");
    expect(sentences.at(-1)).toBe("알려진 유산이 5km 안에 없을 때의 비율은 계산하지 못했습니다.");
    expect(sentences.join(" ")).not.toContain("40.0%");
  });
});

describe("법령 확인일", () => {
  it("확인한 날짜를 적는다", () => {
    expect(lawCheckedText(makeZoneAnalysis())).toBe("법령 확인일 2026. 12. 20.");
  });
});

describe("분석 정보", () => {
  it("분석 ID, 모델 버전, 데이터 상태, 분석 시각, 만든 시각을 적는다", () => {
    const rows = analysisRows(makeZoneAnalysis(), "2026-12-22T05:00:00Z");

    expect(rows).toEqual([
      ["분석 ID", "R1-0000000000"],
      ["모델 버전", "risk-1.0"],
      ["데이터 상태", DATA_STATUS_LABELS.simulated],
      ["분석 시각", "2026. 12. 26. 12:00"],
      ["문서를 만든 시각", "2026. 12. 22. 14:00"],
    ]);
  });
});
