import { afterEach, describe, expect, it } from "vitest";
import { adoptionMet, comparedMethods, embeddingTables, modelName, referenceName } from "@/lib/embedding/content";
import { embeddingMessages } from "@/lib/embedding/messages";
import { makeEmbeddingResult } from "@/lib/embedding/testing";
import { setLanguage } from "@/lib/i18n/language";

afterEach(() => setLanguage("ko"));

const rowsOf = (kind: "full" | "environment_only", area: number) =>
  embeddingTables(makeEmbeddingResult(), kind)!.find((table) => table.areaPercent === area)!.rows;

describe("embeddingTables", () => {
  it("1km 완충의 상위 15%와 65%만 방법의 순서대로 만든다", () => {
    const tables = embeddingTables(makeEmbeddingResult(), "full")!;
    expect(tables.map((table) => table.areaPercent)).toEqual([15, 65]);
    expect(tables[0]!.rows.map((row) => row.key)).toEqual(["current", "ring", "own"]);
    expect(rowsOf("full", 15).map((row) => row.captured?.site_percent)).toEqual([41.1, 52.2, 55.5]);
    expect(rowsOf("full", 65).map((row) => row.captured?.site_percent)).toEqual([81.1, 82.3, 84.4]);
  });

  it("고른 점수의 수를 읽고, 0m 완충의 수는 쓰지 않는다", () => {
    expect(rowsOf("environment_only", 15).map((row) => row.captured?.site_percent)).toEqual([21.1, 44.4, 46.6]);
    expect(rowsOf("environment_only", 65).map((row) => row.difference?.difference ?? null)).toEqual([null, -1.1, 4.4]);
    expect(rowsOf("full", 15).map((row) => row.difference?.difference ?? null)).toEqual([null, 11.1, 14.4]);
  });

  it("지금 방식은 기준이며 차이가 없고, 참고 방법만 표시와 까닭이 붙는다", () => {
    const rows = rowsOf("full", 15);
    expect(rows.map((row) => row.baseline)).toEqual([true, false, false]);
    expect(rows.map((row) => row.name)).toEqual(["지금 방식(구간별 비율)", "둘레 값", "자기 칸 값(참고)"]);
    expect(rows.map((row) => row.referenceReason)).toEqual([null, null, "시험용 참고 까닭 문장입니다."]);
  });

  it("값이 없는 면적은 null이고 0으로 바꾸지 않는다", () => {
    const value = makeEmbeddingResult();
    const entry = value.by_buffer[1]!;
    const result = {
      ...value,
      by_buffer: [{ ...entry, full: { ...entry.full, ring: [] }, differences: { ...entry.differences, full: { ...entry.differences.full, own: [] } } }],
    };
    const [first] = embeddingTables(result, "full")!;
    expect(first!.rows[1]!.captured).toBeNull();
    expect(first!.rows[2]!.difference).toBeNull();
  });

  it("1km 완충의 결과가 없으면 null이다", () => {
    const value = makeEmbeddingResult();
    expect(embeddingTables({ ...value, by_buffer: value.by_buffer.slice(0, 1) }, "full")).toBeNull();
  });
});

describe("referenceName", () => {
  it("표시가 없으면 붙이고, 어느 언어의 표시든 이미 있으면 두 번 붙이지 않는다", () => {
    expect(referenceName("자기 칸 값")).toBe("자기 칸 값(참고)");
    expect(referenceName("자기 칸 값(참고)")).toBe("자기 칸 값(참고)");
    setLanguage("en");
    expect(referenceName("Own-cell values")).toBe("Own-cell values (for reference)");
    expect(referenceName("Own-cell values (for reference)")).toBe("Own-cell values (for reference)");
    // 영어 화면에 한국어 이름이 남아 있어도(다시 받는 중) 겹치지 않는다.
    expect(referenceName("자기 칸 값(참고)")).toBe("자기 칸 값(참고)");
  });
});

describe("adoptionMet", () => {
  it("판정 결과의 충족 여부만 본다", () => {
    const value = makeEmbeddingResult();
    expect(adoptionMet(value)).toBe(false);
    const met = { ...value, adoption: { ...value.adoption, models: [{ key: "ring" as const, met: true, reasons: [] }] } };
    expect(adoptionMet(met)).toBe(true);
    expect(modelName(met, "ring")).toBe("둘레 값");
  });
});

describe("comparedMethods", () => {
  it("방법마다 표와 같은 이름과 서버의 설명을 차례대로 준다", () => {
    expect(comparedMethods(makeEmbeddingResult())).toEqual([
      { key: "current", name: "지금 방식(구간별 비율)", description: "시험용 지금 방식 설명입니다." },
      { key: "ring", name: "둘레 값", description: "시험용 둘레 값 설명입니다." },
      { key: "own", name: "자기 칸 값(참고)", description: "시험용 자기 칸 값 설명입니다." },
    ]);
  });
});

describe("embeddingMessages", () => {
  it("읽는 순간의 언어로 주고, 수는 두 언어에 모두 있다", () => {
    const korean = embeddingMessages.replaced("2020", "10m", "1");
    expect(korean).toBe(
      "환경 유사도를, 구글의 AlphaEarth 위성 임베딩(2020년, 10m)과 지정유산 1건의 위치로 학습한 분류기의 값으로 바꾸고, 지금 방식과 같은 공간 블록 검증으로 견주었습니다.",
    );
    setLanguage("en");
    expect(embeddingMessages.title).toBe("What if we used a pretrained satellite model?");
    expect(embeddingMessages.summary.unmet).toBe("It did not meet the preset rule, so the index is unchanged.");
    expect(embeddingMessages.summary.met).toBe("It met the rule but is not used in the official index.");
    expect(embeddingMessages.replaced("2020", "10 m", "1")).toContain("1 designated heritage site,");
    expect(embeddingMessages.replaced("2020", "10 m", "232")).toContain("232 designated heritage sites,");
    expect(embeddingMessages.otherAnalysis("R1-x")).toBe("This comparison was made with a different analysis (R1-x).");
    setLanguage("ko");
    expect(embeddingMessages.summary.unmet).toBe("기준을 충족하지 않아 지수는 바꾸지 않았습니다.");
    expect(embeddingMessages.otherAnalysis("R1-x")).toBe("지금 분석이 아닌 R1-x로 비교한 결과입니다.");
  });
});
