import { describe, expect, it } from "vitest";
import { setLanguage } from "@/lib/i18n/language";
import type { ZoneRecord } from "@/lib/zone/record";
import { writeDocument } from "./document";
import { MAX_FILE_BYTES, planFile, planFileName, readPlanFile } from "./file";
import { MAX_ALTERNATIVES, MAX_VERSIONS, type Plan } from "./model";
import {
  addAlternative,
  asImported,
  createAlternative,
  createPlan,
  duplicateAlternative,
  nextAlternativeName,
  nextPlanName,
  nextVersionName,
  oldestVersion,
  removeAlternative,
  restoreVersion,
  saveVersion,
  setBaseline,
} from "./operations";
import { alternative, analyzed, form, plan, planZone, square } from "./testing";

const NOW = new Date("2026-12-31T03:04:05Z");

const zone = (id: string, buffer: string): ZoneRecord => ({
  id,
  name: `시험 ${id}`,
  geometry: square(),
  form: form({ buffer }),
});

describe("기본 이름", () => {
  it("대안은 A부터 쓰지 않은 글자, 계획과 버전은 가장 큰 번호의 다음이다. 두 언어의 이름을 함께 본다", () => {
    expect(nextAlternativeName([])).toBe("대안 A");
    expect(nextAlternativeName([{ name: "대안 A" }, { name: "Alternative C" }, { name: "내 안" }])).toBe("대안 B");
    expect(nextPlanName([{ name: "계획 1" }, { name: "Plan 3" }, { name: "계획 3안" }])).toBe("계획 4");
    expect(nextVersionName([])).toBe("버전 1");
    setLanguage("en");
    expect(nextAlternativeName([{ name: "대안 A" }])).toBe("Alternative B");
    expect(nextPlanName([])).toBe("Plan 1");
    expect(nextVersionName([{ name: "버전 2" }])).toBe("Version 3");
  });
});

describe("대안 만들기와 고치기", () => {
  it("지도의 구역을 복사해 담고 주변 거리는 첫 구역의 것을 쓴다", () => {
    const zones = [zone("z-1", "700"), zone("z-2", "300")];
    const made = createAlternative(zones, "대안 A");
    expect(made.buffer).toBe("700");
    expect(made.zones.map((item) => item.name)).toEqual(["시험 z-1", "시험 z-2"]);
    // 지도에서 바꿔도 대안의 것은 그대로다.
    zones[0]!.form.buildingArea = "9999";
    (zones[0]!.geometry.coordinates[0] as [number, number][])[0] = [0, 0];
    expect(made.zones[0]!.form.buildingArea).toBe("");
    expect(made.zones[0]!.geometry.coordinates[0]![0]).toEqual([129.3, 35.9]);
    // 같은 구역을 두 번 담아도 번호가 겹치지 않는다.
    expect(new Set([...made.zones, ...createAlternative(zones, "B").zones].map((item) => item.id)).size).toBe(4);

    const created = createPlan("계획 1", made, NOW);
    expect(created).toMatchObject({ name: "계획 1", memo: "", baselineId: made.id, versions: [] });
    expect(created.createdAt).toBe(NOW.toISOString());
  });

  it("복제는 결과까지 복사해 원래 대안 바로 뒤에 둔다. 여섯이 차면 더하지 않는다", () => {
    const base = plan({ alternatives: [analyzed(alternative("A")), alternative("B")] });
    const { plan: copied, id } = duplicateAlternative(base, "A", "대안 C");
    expect(copied.alternatives.map((item) => item.name)).toEqual(["대안 A", "대안 C", "대안 B"]);
    const copy = copied.alternatives[1]!;
    expect(copy.id).toBe(id);
    expect(copy.id).not.toBe("A");
    expect(copy.result).toEqual(base.alternatives[0]!.result);
    expect(copy.zones).not.toBe(base.alternatives[0]!.zones);
    expect(copied.baselineId).toBe("A");

    let full: Plan = base;
    while (full.alternatives.length < MAX_ALTERNATIVES) full = duplicateAlternative(full, "A", "x").plan;
    expect(duplicateAlternative(full, "A", "y")).toEqual({ plan: full, id: null });
    expect(addAlternative(full, alternative("Z"))).toBe(full);
  });

  it("기준안을 지우면 첫 대안이 기준안이 되고, 모두 지우면 비어 있다", () => {
    const base = setBaseline(plan(), "B");
    expect(base.baselineId).toBe("B");
    expect(setBaseline(base, "없음")).toBe(base);
    const removed = removeAlternative(base, "B");
    expect(removed.baselineId).toBe("A");
    expect(removeAlternative(removed, "A")).toMatchObject({ alternatives: [], baselineId: null });
    expect(addAlternative(removeAlternative(removed, "A"), alternative("C")).baselineId).toBe("C");
  });
});

describe("버전", () => {
  const base = plan({ alternatives: [analyzed(alternative("A")), analyzed(alternative("B"))] });

  it("지금 값이 아닌 대안은 결과 없이 남긴다. 되돌리면 대안과 기준안이 버전의 것이 된다", () => {
    const saved = saveVersion(setBaseline(base, "B"), { name: "버전 1", now: NOW, current: new Set(["A"]) });
    const [version] = saved.versions;
    expect(version).toMatchObject({ name: "버전 1", savedAt: NOW.toISOString(), fromFile: false, baselineId: "B" });
    expect(version!.alternatives[0]!.result).not.toBeNull();
    expect(version!.alternatives[1]!.result).toBeNull();
    // 뒤에 대안을 바꿔도 버전은 그대로다.
    const edited = removeAlternative({ ...saved, alternatives: [...saved.alternatives, alternative("C")] }, "B");

    const restored = restoreVersion(edited, version!.id);
    expect(restored.alternatives.map((item) => item.id)).toEqual(["A", "B"]);
    expect(restored.baselineId).toBe("B");
    expect(restored.alternatives[0]!.result).toEqual(base.alternatives[0]!.result);
    expect(restored.versions).toBe(edited.versions);
    expect(restoreVersion(edited, "없음")).toBe(edited);
  });

  it("스물이 차면 가장 오래된 것을 지우고 남긴다", () => {
    let current = base;
    for (let index = 0; index < MAX_VERSIONS; index += 1) {
      const now = new Date(Date.UTC(2026, 11, 31, 0, index));
      current = saveVersion(current, { name: `버전 ${index + 1}`, now, current: new Set() });
    }
    // 시각이 가장 이른 것이 목록의 앞이 아니어도 그것을 지운다.
    const reordered = { ...current, versions: [...current.versions].reverse() };
    expect(oldestVersion(reordered.versions)!.name).toBe("버전 1");
    const next = saveVersion(reordered, { name: "새 버전", now: NOW, current: new Set() });
    expect(next.versions).toHaveLength(MAX_VERSIONS);
    expect(next.versions.map((version) => version.name)).not.toContain("버전 1");
    expect(next.versions.at(-1)!.name).toBe("새 버전");
  });

  it("파일의 기록을 되돌리면 결과를 버린다", () => {
    const saved = saveVersion(base, { name: "v", now: NOW, current: new Set(["A", "B"]) });
    const imported = asImported(saved, NOW);
    const restored = restoreVersion(imported, imported.versions[0]!.id);
    expect(restored.alternatives.map((item) => item.result)).toEqual([null, null]);
  });
});

describe("파일", () => {
  const saved = saveVersion(
    plan({ alternatives: [analyzed(alternative("A")), alternative("B")], baselineId: "B" }),
    { name: "버전 1", now: NOW, current: new Set(["A"]) },
  );

  it("이름에는 한국 시간의 날짜와 시각만 넣는다", () => {
    expect(planFileName(new Date("2026-12-31T15:30:00Z"))).toBe("chigis-plan-20270101-0030.json");
    expect(planFile(saved, NOW).name).toBe("chigis-plan-20261231-1204.json");
  });

  it("불러오면 새 계획이 된다: 번호를 새로 매기고 지금 결과는 버리며 버전은 파일의 기록이다", async () => {
    const { text } = planFile(saved, NOW);
    const later = new Date("2027-01-01T00:00:00Z");
    const read = await readPlanFile(new File([text], "a.json"), later);
    if (!read.ok) throw new Error("읽지 못했습니다.");
    const imported = read.plan;

    expect(imported.id).not.toBe(saved.id);
    expect(imported.createdAt).toBe(later.toISOString());
    expect(imported.alternatives.map((item) => item.result)).toEqual([null, null]);
    expect(imported.alternatives.map((item) => item.id)).not.toContain("A");
    // 기준안과 버전 안의 번호도 함께 바뀐다.
    expect(imported.baselineId).toBe(imported.alternatives[1]!.id);
    const [version] = imported.versions;
    expect(version!.fromFile).toBe(true);
    expect(version!.alternatives.map((item) => item.id)).toEqual(imported.alternatives.map((item) => item.id));
    expect(version!.baselineId).toBe(imported.baselineId);
    expect(version!.alternatives[0]!.result).toEqual(saved.versions[0]!.alternatives[0]!.result);
    // 도형은 글자까지 같다.
    const geometries = (source: Plan) =>
      source.alternatives.flatMap((item) => item.zones.map((z) => JSON.stringify(z.geometry)));
    expect(geometries(imported)).toEqual(geometries(saved));

    const again = await readPlanFile(new File([text], "a.json"), later);
    expect(again.ok && again.plan.id).not.toBe(imported.id);
  });

  it("너무 크면 읽지 않고, 글이 아니면 notJson, 틀린 곳은 알려 준다", async () => {
    const big = new File(["x".repeat(MAX_FILE_BYTES + 1)], "big.json");
    await expect(readPlanFile(big, NOW)).resolves.toEqual({ ok: false, reason: "tooBig" });
    const binary = new File([new Uint8Array([0xff, 0xfe, 0x00])], "x.json");
    await expect(readPlanFile(binary, NOW)).resolves.toEqual({ ok: false, reason: "notJson" });
    const wrong = plan({ alternatives: [alternative("A", { zones: [planZone(1, { name: "  " })] })] });
    await expect(readPlanFile(new File([writeDocument(wrong)], "y.json"), NOW)).resolves.toEqual({
      ok: false,
      reason: "badShape",
      place: { version: null, alternative: 1, zone: 1 },
    });
  });
});
