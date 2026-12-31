import { describe, expect, it } from "vitest";
import { readDocument, writeDocument } from "./document";
import { MAX_ALTERNATIVES, MAX_ALTERNATIVE_ZONES, MAX_VERSIONS, type Alternative, type Plan } from "./model";
import { saveVersion } from "./operations";
import { alternative, analyzed, form, plan, planZone, square } from "./testing";

/** 결과와 버전이 있는 계획 */
function full(): Plan {
  const base = plan({ alternatives: [analyzed(alternative("A")), alternative("B")], memo: "메모 🙂" });
  return saveVersion(base, { name: "버전 1", now: new Date("2026-12-31T01:00:00Z"), current: new Set(["A"]) });
}

type Json = Record<string, unknown>;

/** `plan.alternatives[1].zones[0].shape` 자리의 값을 바꾼 글 */
function broken(path: string, value: unknown, source: Plan = full()): string {
  const copy = JSON.parse(writeDocument(source)) as Json;
  const steps = path.replaceAll("[", ".").replaceAll("]", "").split(".");
  const last = steps.pop()!;
  const holder = steps.reduce((node, step) => node[step] as Json, copy);
  if (value === undefined) delete holder[last];
  else holder[last] = value;
  return JSON.stringify(copy);
}

const top = { version: null, alternative: null, zone: null };

describe("계획의 저장 모양", () => {
  it("쓴 것을 읽으면 그대로이고, 도형의 좌표는 글자까지 같다", () => {
    const source = full();
    const text = writeDocument(source);
    const read = readDocument(text);

    expect(read).toEqual({ ok: true, plan: source });
    if (!read.ok) return;
    expect(JSON.stringify(read.plan.alternatives[0]!.zones[0]!.geometry)).toBe(
      JSON.stringify(source.alternatives[0]!.zones[0]!.geometry),
    );
    expect(writeDocument(read.plan)).toBe(text);
  });

  it("파일의 모양은 format, version, exported_at, plan, shapes다", () => {
    const written = JSON.parse(writeDocument(full(), new Date("2026-12-31T02:00:00Z"))) as Json;
    expect(Object.keys(written)).toEqual(["format", "version", "exported_at", "plan", "shapes"]);
    expect(written).toMatchObject({ format: "chigis.plan", version: 1, exported_at: "2026-12-31T02:00:00.000Z" });
  });

  it("같은 도형은 한 번만 담는다. 대안·버전·보낸 값이 번호로 가리킨다", () => {
    const written = JSON.parse(writeDocument(full())) as { shapes: unknown[]; plan: Json };
    // 구역 둘의 도형뿐이다(대안 A·B와 버전, 보낸 값이 모두 같은 도형).
    expect(written.shapes).toHaveLength(2);
    expect(JSON.stringify(written.plan)).not.toContain("coordinates");
  });

  it("JSON이 아니면 notJson, CHIGIS 계획이 아니면 notPlan, 더 새로운 번호는 newer다", () => {
    expect(readDocument("{")).toEqual({ ok: false, reason: "notJson" });
    for (const other of ["null", "[]", "{}", JSON.stringify({ type: "FeatureCollection", features: [] })]) {
      expect(readDocument(other), other).toEqual({ ok: false, reason: "notPlan" });
    }
    expect(readDocument(broken("version", 2))).toEqual({ ok: false, reason: "newer" });
    expect(readDocument(broken("version", "1"))).toEqual({ ok: false, reason: "badShape", place: top });
  });

  it.each([
    ["plan.name", "  ", top],
    ["plan.createdAt", "어제", top],
    ["plan.baselineId", "없는 대안", top],
    ["plan.alternatives[1].buffer", 500, { ...top, alternative: 2 }],
    ["plan.alternatives[1].zones[1].name", 3, { ...top, alternative: 2, zone: 2 }],
    ["plan.alternatives[0].zones[1].shape", 9, { ...top, alternative: 1, zone: 2 }],
    ["plan.alternatives[1].zones[0].form.developmentType", "castle", { ...top, alternative: 2, zone: 1 }],
    ["plan.alternatives[0].result.digest.risk.shares", [], { ...top, alternative: 1 }],
    ["plan.alternatives[0].result.digest.risk.mean", null, { ...top, alternative: 1 }],
    ["plan.alternatives[0].result.digest.zoneHighShares", [1], { ...top, alternative: 1 }],
    ["plan.alternatives[0].result.digest.opinion.zoneIndexes", [2], { ...top, alternative: 1 }],
    ["plan.alternatives[0].result.input.buffer_m", "500", { ...top, alternative: 1 }],
    ["plan.alternatives[0].zones", [], { ...top, alternative: 1 }],
    ["plan.versions[0].savedAt", undefined, { ...top, version: 1 }],
    ["plan.versions[0].fromFile", "no", { ...top, version: 1 }],
    ["plan.versions[0].alternatives[1].zones[0].shape", -1, { version: 1, alternative: 2, zone: 1 }],
  ])("%s가 틀리면 고쳐 읽지 않고 자리를 알린다", (path, value, place) => {
    expect(readDocument(broken(path, value))).toEqual({ ok: false, reason: "badShape", place });
  });

  it("도형이 틀리면 그 도형을 처음 쓰는 구역을 알린다", () => {
    expect(readDocument(broken("shapes[1].coordinates", [[[0, 0], [1, 1]]]))).toEqual({
      ok: false,
      reason: "badShape",
      place: { version: null, alternative: 1, zone: 2 },
    });
  });

  it("번호가 겹치면 틀린 것이다", () => {
    const twice = plan({ alternatives: [alternative("A"), alternative("A")] });
    expect(readDocument(writeDocument(twice))).toEqual({ ok: false, reason: "badShape", place: top });
  });

  it("한도를 넘으면 limits다", () => {
    const zones = Array.from({ length: MAX_ALTERNATIVE_ZONES + 1 }, (_, index) => planZone(index + 1));
    const many = Array.from({ length: MAX_ALTERNATIVES + 1 }, (_, index) => alternative(String(index)));
    const versions = Array.from({ length: MAX_VERSIONS + 1 }, (_, index) => ({
      id: `v-${index}`,
      name: `버전 ${index}`,
      savedAt: "2026-12-31T00:00:00Z",
      fromFile: false,
      baselineId: null,
      alternatives: [],
    }));
    const cases: [Plan, object][] = [
      [plan({ alternatives: [alternative("A", { zones })] }), { ...top, alternative: 1 }],
      [plan({ alternatives: many }), top],
      [plan({ versions }), top],
      [plan({ memo: "가".repeat(1001) }), top],
      [plan({ name: "가".repeat(51) }), top],
      [plan({ alternatives: [alternative("A", { name: "a".repeat(51) })] }), { ...top, alternative: 1 }],
    ];
    for (const [source, place] of cases) {
      expect(readDocument(writeDocument(source))).toEqual({ ok: false, reason: "limits", place });
    }
    // 한도까지는 읽는다(글자는 코드 포인트로 센다).
    const edge = plan({ memo: "🙂".repeat(1000), name: "🙂".repeat(50) });
    expect(readDocument(writeDocument(edge)).ok).toBe(true);
  });

  it("기준안이 비어 있는데 대안이 있으면 첫 대안이 기준안이다", () => {
    const read = readDocument(broken("plan.baselineId", null));
    expect(read.ok && read.plan.baselineId).toBe("A");
    const empty = readDocument(writeDocument(plan({ alternatives: [] })));
    expect(empty.ok && empty.plan.baselineId).toBeNull();
  });
});

/** 저장 크기: 대안 6 × 구역 10 × 버전 20. 버전마다 조건 하나를 바꿔 다시 분석한 것으로 본다. */
function large(corners: number): Plan {
  let current: Plan = plan({
    alternatives: Array.from({ length: MAX_ALTERNATIVES }, (_, a) =>
      analyzed(
        alternative(`대안${a}`, {
          zones: Array.from({ length: MAX_ALTERNATIVE_ZONES }, (_, z) =>
            planZone(z + 1, {
              id: `z-${a}-${z}`,
              // 소수 여덟 자리까지 있는 실제 좌표 같은 값
              geometry: square(129.21234567 + a * 0.01 + z * 0.003, 35.81234567, 0.00212345, corners),
              form: form({ buildingArea: "12000", excavationDepth: "3.5" }),
            }),
          ),
        }),
      ),
    ),
  });
  for (let version = 1; version <= MAX_VERSIONS; version += 1) {
    const changed: Alternative[] = current.alternatives.map((item) =>
      analyzed({ ...item, buffer: String(500 + version), result: null }),
    );
    current = saveVersion(
      { ...current, alternatives: changed },
      { name: `버전 ${version}`, now: new Date(Date.UTC(2026, 11, 31, version % 24)), current: new Set(changed.map((i) => i.id)) },
    );
  }
  return current;
}

describe("가장 큰 계획의 저장 크기", () => {
  it.each([50, 200])("꼭짓점 %i개 구역", (corners) => {
    const source = large(corners);
    const text = writeDocument(source);
    const bytes = new TextEncoder().encode(text).length;
    const shapes = (JSON.parse(text) as { shapes: unknown[] }).shapes.length;
    // localStorage는 글자(UTF-16) 수로 셈하는 일이 많아 둘 다 적는다.
    console.info(`[저장 크기] 꼭짓점 ${corners}: ${text.length}자, UTF-8 ${bytes}바이트, 도형 ${shapes}개`);

    expect(shapes).toBe(MAX_ALTERNATIVES * MAX_ALTERNATIVE_ZONES);
    const read = readDocument(text);
    expect(read.ok && read.plan.versions).toHaveLength(MAX_VERSIONS);
    // 파일로 내보낸 것을 다시 불러올 수 있는 크기(5MB)보다 작다.
    expect(bytes).toBeLessThan(5 * 1024 * 1024);
  });
});
