import { beforeEach, describe, expect, it } from "vitest";
import { resolveOpen } from "@/lib/panels";
import { initialMapState, useMapStore } from "@/lib/store";

const state = () => useMapStore.getState();

beforeEach(() => {
  useMapStore.setState(initialMapState);
});

describe("레이어 설정", () => {
  it("처음에는 종합 위험도를 5단계·72%로 보이고 지정구역·하천·시 경계를 켠다", () => {
    expect(state()).toMatchObject({
      viewKind: "risk",
      heritageType: "tomb",
      scale: "classes",
      opacity: 0.72,
      references: { designated: true, protection: false, waterways: true, boundary: true },
    });
  });

  it("지표·유형·표시 방식·불투명도를 바꾼다. 유형은 다른 지표를 봐도 기억한다", () => {
    state().setViewKind("type");
    state().setHeritageType("fortress");
    state().setViewKind("confidence");
    state().setScale("continuous");
    state().setOpacity(0.4);
    expect(state()).toMatchObject({ viewKind: "confidence", heritageType: "fortress", scale: "continuous", opacity: 0.4 });
  });

  it("불투명도는 0과 1 사이에 둔다", () => {
    state().setOpacity(1.7);
    expect(state().opacity).toBe(1);
    state().setOpacity(-1);
    expect(state().opacity).toBe(0);
  });

  it("참고 레이어를 하나씩 켜고 끈다", () => {
    state().setReference("protection", true);
    state().setReference("waterways", false);
    expect(state().references).toEqual({ designated: true, protection: true, waterways: false, boundary: true });
  });
});

describe("지도 선택과 이동", () => {
  it("격자 선택은 처음에 켜져 있고 끌 수 있다", () => {
    expect(state().cellSelectionEnabled).toBe(true);
    state().setCellSelectionEnabled(false);
    expect(state().cellSelectionEnabled).toBe(false);
  });

  it("같은 범위를 다시 부탁해도 새 부탁으로 센다", () => {
    state().requestBounds([129, 35, 130, 36]);
    const first = state().boundsRequest;
    state().requestBounds([129, 35, 130, 36]);
    expect(state().boundsRequest).toEqual({ bounds: [129, 35, 130, 36], id: first!.id + 1 });
  });

  it("지도 파일 다시 받기를 부탁하면 오류 표시를 지운다", () => {
    state().setTileError(true);
    state().retryTiles();
    expect(state()).toMatchObject({ tileError: false, tileRetry: 1 });
  });
});

describe("패널", () => {
  it("화면 어디서나 열 수 있고, 오른쪽에는 하나만 열린다", () => {
    state().openPanel("info", true);
    state().openPanel("cell", true);
    expect(resolveOpen(state().panels, true)).toEqual({ layers: true, info: false, cell: true, zone: false });
    state().togglePanel("cell", true);
    expect(resolveOpen(state().panels, true)).toEqual({ layers: true, info: false, cell: false, zone: false });
    state().closePanel("layers");
    expect(resolveOpen(state().panels, true).layers).toBe(false);
  });
});
