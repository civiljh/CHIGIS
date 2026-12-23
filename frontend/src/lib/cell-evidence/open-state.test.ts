import { beforeEach, describe, expect, it } from "vitest";
import { initialEvidenceOpenState, isTypeOpen, useEvidenceOpenStore } from "@/lib/cell-evidence/open-state";

const state = () => useEvidenceOpenStore.getState();

beforeEach(() => {
  useEvidenceOpenStore.setState(initialEvidenceOpenState);
});

describe("펼침 상태", () => {
  it("처음에는 첫 항목만 펼쳐 있고 유형은 모두 접혀 있다", () => {
    expect(state().sections).toEqual({ types: true, confidence: false, terrain: false, missing: false, sources: false });
    for (const key of ["tomb", "buddhist", "fortress", "living"] as const) {
      expect(isTypeOpen(state(), key, false)).toBe(false);
    }
  });

  it("사용자가 여닫은 것을 그대로 기억한다", () => {
    state().setSection("terrain", true);
    state().setSection("types", false);
    state().setType("tomb", true, { farAuto: false });

    expect(state().sections).toMatchObject({ terrain: true, types: false, confidence: false });
    expect(isTypeOpen(state(), "tomb", false)).toBe(true);
    expect(isTypeOpen(state(), "living", false)).toBe(false);

    state().setType("tomb", false, { farAuto: false });
    expect(isTypeOpen(state(), "tomb", false)).toBe(false);
  });

  it("먼 격자에서 저절로 펼치는 유형은 다른 격자에서 접었더라도 펼쳐 보인다", () => {
    state().setType("living", true, { farAuto: false });
    state().setType("living", false, { farAuto: false });

    expect(isTypeOpen(state(), "living", true)).toBe(true);
    expect(isTypeOpen(state(), "living", false)).toBe(false);
  });

  it("먼 격자에서 그 유형을 접으면 접힌 채로 둔다", () => {
    state().setType("fortress", false, { farAuto: true });

    expect(isTypeOpen(state(), "fortress", true)).toBe(false);
    expect(isTypeOpen(state(), "tomb", true)).toBe(false);
    expect(isTypeOpen(state(), "fortress", false)).toBe(false);
  });

  it("그 뒤 사용자가 다른 유형을 펼쳤다면 그 유형이 저절로 펼치는 유형이어도 펼쳐 보인다", () => {
    state().setType("fortress", false, { farAuto: true });
    state().setType("tomb", true, { farAuto: false });

    expect(isTypeOpen(state(), "tomb", true)).toBe(true);
  });

  it("먼 격자에서 다시 펼치면 처음 규칙으로 돌아간다", () => {
    state().setType("fortress", false, { farAuto: true });
    state().setType("fortress", true, { farAuto: true });

    expect(isTypeOpen(state(), "fortress", true)).toBe(true);
    expect(isTypeOpen(state(), "buddhist", true)).toBe(true);
  });
});
