import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/lib/api";
import { analyzeZone } from "@/lib/api";
import { reportInputOf } from "@/lib/zone/report-input";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE, memoryStorage } from "@/lib/zone/testing";
import { makeZoneAnalysis } from "@/test-utils/api-fixtures";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof Api>();
  return { ...original, analyzeZone: vi.fn() };
});

const state = () => useZoneStore.getState();
const analysis = makeZoneAnalysis();

beforeEach(() => {
  state().reset();
  state().load(memoryStorage());
  vi.mocked(analyzeZone).mockReset().mockResolvedValue(analysis);
});

async function analyzed(): Promise<string> {
  const id = state().addZone(SQUARE)!;
  state().setCondition(id, "developmentType", "public");
  await state().analyze(id);
  return id;
}

describe("보고서에 넘기는 자료", () => {
  it("지금 이름과 도형, 보낸 요청, 받은 결과를 준다", async () => {
    const id = await analyzed();
    state().renameZone(id, "보고할 구역");

    expect(reportInputOf(id)).toEqual({
      zone: { name: "보고할 구역", geometry: SQUARE },
      request: state().results[id]?.request,
      analysis,
    });
    expect(reportInputOf(id)?.request.name).toBe("구역 1");
  });

  it("분석하지 않았거나 없는 구역이면 null이다", () => {
    const id = state().addZone(SQUARE)!;

    expect(reportInputOf(id)).toBeNull();
    expect(reportInputOf("없는 구역")).toBeNull();
  });

  it.each<[string, (id: string) => void]>([
    ["조건", (id) => state().setCondition(id, "buildingArea", "5")],
    ["주변 거리", (id) => state().setCondition(id, "buffer", "600")],
    ["도형", (id) => state().updateGeometry(id, OTHER_SQUARE)],
    ["입력(오류)", (id) => state().setCondition(id, "floorsAbove", "-1")],
  ])("%s가 바뀌어 결과가 오래되면 null이다", async (_, change) => {
    const id = await analyzed();

    change(id);

    expect(reportInputOf(id)).toBeNull();
  });
});
