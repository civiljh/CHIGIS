import { describe, expect, it } from "vitest";
import { buildAlternative, needsAnalysis, parseBuffer, resultState, sameInput } from "./input";
import { alternative, analyzed, form, planZone, square } from "./testing";

const ANALYSIS = "R1-0000000000";

describe("대안의 분석 요청", () => {
  it("대안의 주변 거리를 쓰고 구역의 주변 거리는 쓰지 않는다", () => {
    const zones = [planZone(1, { form: form({ buffer: "900", buildingArea: "1,200" }) }), planZone(2)];
    const built = buildAlternative(alternative("A", { buffer: "300", zones }));
    if (!built.ok) throw new Error("요청을 만들지 못했습니다.");

    expect(built.request.name).toBe("대안 A");
    expect(built.request.buffer_m).toBe(300);
    expect(built.request.zones.map((zone) => zone.name)).toEqual(["시험 구역 1", "시험 구역 2"]);
    expect(built.request.zones[0]!.conditions).toMatchObject({ development_type: "housing", building_area_m2: 1200 });
    // 서버는 모르는 항목을 거부한다.
    expect(Object.keys(built.request.zones[0]!).sort()).toEqual(["conditions", "geometry", "name"]);
    expect(built.input).toEqual({
      buffer_m: 300,
      zones: built.request.zones.map(({ geometry, conditions }) => ({ geometry, conditions })),
    });
  });

  it("주변 거리는 비우면 500m이고, 틀리면 까닭을 나눠 알린다", () => {
    expect(parseBuffer("")).toBe(500);
    expect(parseBuffer("1,000")).toBe(1000);
    for (const wrong of ["99", "1001", "250.5", "백"]) expect(parseBuffer(wrong)).toBeNull();

    expect(buildAlternative(alternative("A", { buffer: "50" }))).toEqual({
      ok: false,
      bufferInvalid: true,
      zoneIds: [],
    });
    const zones = [planZone(1), planZone(2, { form: form({ developmentType: "" }) })];
    expect(buildAlternative(alternative("A", { zones }))).toEqual({ ok: false, bufferInvalid: false, zoneIds: ["z-2"] });
    expect(buildAlternative(alternative("A", { zones: [] })).ok).toBe(false);
  });

  it("보낸 값만 견준다: 이름은 상관없고 순서·도형·조건·주변 거리는 상관있다", () => {
    const base = alternative("A");
    const input = (source = base) => {
      const built = buildAlternative(source);
      if (!built.ok) throw new Error("요청을 만들지 못했습니다.");
      return built.input;
    };
    const same = (source: ReturnType<typeof alternative>) => sameInput(input(), input(source));

    const renamed = base.zones.map((zone) => ({ ...zone, name: "바꾼 이름" }));
    expect(same({ ...base, name: "바꾼 대안", zones: renamed })).toBe(true);
    // 같은 값을 다르게 적어도 같다.
    expect(same({ ...base, buffer: "" })).toBe(true);
    expect(same({ ...base, buffer: "600" })).toBe(false);
    expect(same({ ...base, zones: [...base.zones].reverse() })).toBe(false);
    expect(same({ ...base, zones: [planZone(1, { geometry: square(129.3) }), planZone(2)] })).toBe(false);
    expect(same({ ...base, zones: [planZone(1, { form: form({ floorsAbove: "3" }) }), planZone(2)] })).toBe(false);
    // 비움과 0은 다르다.
    expect(same({ ...base, zones: [planZone(1, { form: form({ excavationDepth: "0" }) }), planZone(2)] })).toBe(false);
  });
});

describe("저장해 둔 결과가 지금 값인지", () => {
  const done = analyzed(alternative("A"));

  it("분석하지 않았으면 none, 지금 입력과 지금 분석이면 current다", () => {
    expect(resultState(alternative("A"), ANALYSIS)).toBe("none");
    expect(resultState(done, ANALYSIS)).toBe("current");
    expect(resultState({ ...done, name: "이름만 바꿈" }, ANALYSIS)).toBe("current");
    expect(needsAnalysis(done, ANALYSIS)).toBe(false);
  });

  it("어긋난 까닭을 셋으로 나눈다: 입력을 만들 수 없음, 고침, 서버의 분석이 바뀜", () => {
    expect(resultState({ ...done, buffer: "5" }, ANALYSIS)).toBe("invalid");
    expect(resultState({ ...done, buffer: "700" }, ANALYSIS)).toBe("edited");
    expect(resultState(done, "R1-ffffffffff")).toBe("server");
    // 고친 것과 분석이 바뀐 것이 함께면 고친 것을 먼저 말한다.
    expect(resultState({ ...done, buffer: "700" }, "R1-ffffffffff")).toBe("edited");
    expect(needsAnalysis({ ...done, buffer: "700" }, ANALYSIS)).toBe(true);
    expect(needsAnalysis(done, "R1-ffffffffff")).toBe(true);
    // 입력을 만들 수 없는 것은 보내지 않는다.
    expect(needsAnalysis({ ...done, buffer: "5" }, ANALYSIS)).toBe(false);
  });
});
