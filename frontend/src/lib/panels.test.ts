import { describe, expect, it } from "vitest";
import {
  closePanel,
  initialPanelState,
  isPanelId,
  openPanel,
  resolveOpen,
  togglePanel,
  topOverlay,
  type PanelState,
} from "@/lib/panels";

describe("resolveOpen", () => {
  it("넓은 화면에서는 레이어 패널만 기본으로 열려 있다", () => {
    expect(resolveOpen(initialPanelState, true)).toEqual({ layers: true, info: false, cell: false, zone: false });
  });

  it("좁은 화면에서는 모두 닫혀 있다", () => {
    expect(resolveOpen(initialPanelState, false)).toEqual({ layers: false, info: false, cell: false, zone: false });
  });

  it("사용자가 정한 값은 화면 폭의 기본값보다 우선한다", () => {
    const state: PanelState = { layers: false, info: true, cell: null, zone: null, lastOpened: "info" };
    expect(resolveOpen(state, true)).toEqual({ layers: false, info: true, cell: false, zone: false });
  });

  it("넓은 화면에서는 둘 다 열 수 있다", () => {
    const state: PanelState = { layers: true, info: true, cell: null, zone: null, lastOpened: "info" };
    expect(resolveOpen(state, true)).toEqual({ layers: true, info: true, cell: false, zone: false });
  });

  it("둘 다 열린 채 좁아지면 나중에 연 패널만 남긴다", () => {
    expect(resolveOpen({ layers: true, info: true, cell: null, zone: null, lastOpened: "info" }, false)).toEqual({
      layers: false,
      info: true,
      cell: false,
      zone: false,
    });
    expect(resolveOpen({ layers: true, info: true, cell: null, zone: null, lastOpened: "layers" }, false)).toEqual({
      layers: true,
      info: false,
      cell: false,
      zone: false,
    });
  });
});

describe("togglePanel", () => {
  it("넓은 화면에서 안내를 열어도 레이어 패널은 그대로 열려 있다", () => {
    const next = togglePanel(initialPanelState, "info", true);
    expect(resolveOpen(next, true)).toEqual({ layers: true, info: true, cell: false, zone: false });
    expect(next.lastOpened).toBe("info");
  });

  it("열려 있는 패널을 누르면 닫힌다", () => {
    const next = togglePanel(initialPanelState, "layers", true);
    expect(resolveOpen(next, true)).toEqual({ layers: false, info: false, cell: false, zone: false });
  });

  it("좁은 화면에서는 하나를 열면 다른 하나가 닫힌다", () => {
    const layers = togglePanel(initialPanelState, "layers", false);
    expect(resolveOpen(layers, false)).toEqual({ layers: true, info: false, cell: false, zone: false });

    const info = togglePanel(layers, "info", false);
    expect(resolveOpen(info, false)).toEqual({ layers: false, info: true, cell: false, zone: false });
    expect(info.lastOpened).toBe("info");
  });

  it("닫아도 마지막으로 연 패널 기록은 지우지 않는다", () => {
    const opened = togglePanel(initialPanelState, "info", false);
    const closed = togglePanel(opened, "info", false);
    expect(closed.lastOpened).toBe("info");
    expect(resolveOpen(closed, false)).toEqual({ layers: false, info: false, cell: false, zone: false });
  });

  it("원래 상태를 바꾸지 않는다", () => {
    const before: PanelState = { layers: null, info: null, cell: null, zone: null, lastOpened: null };
    togglePanel(before, "info", false);
    expect(before).toEqual({ layers: null, info: null, cell: null, zone: null, lastOpened: null });
  });
});

describe("closePanel", () => {
  it("지정한 패널만 닫는다", () => {
    const state: PanelState = { layers: true, info: true, cell: null, zone: null, lastOpened: "info" };
    expect(resolveOpen(closePanel(state, "info"), true)).toEqual({ layers: true, info: false, cell: false, zone: false });
  });

  it("기본으로 열려 있던 레이어 패널도 닫을 수 있다", () => {
    expect(resolveOpen(closePanel(initialPanelState, "layers"), true).layers).toBe(false);
  });
});

describe("topOverlay", () => {
  it("넓은 화면에서는 겹쳐 열린 패널이 없다", () => {
    expect(topOverlay({ layers: true, info: true, cell: null, zone: null, lastOpened: "info" }, true)).toBeNull();
  });

  it("좁은 화면에서 열려 있는 패널을 돌려준다", () => {
    expect(topOverlay(togglePanel(initialPanelState, "info", false), false)).toBe("info");
    expect(topOverlay(togglePanel(initialPanelState, "layers", false), false)).toBe("layers");
  });

  it("열린 패널이 없으면 null이다", () => {
    expect(topOverlay(initialPanelState, false)).toBeNull();
  });
});

describe("isPanelId", () => {
  it("알려진 패널 이름만 받아들인다", () => {
    expect(isPanelId("layers")).toBe(true);
    expect(isPanelId("info")).toBe(true);
    expect(isPanelId("cell")).toBe(true);
    expect(isPanelId("other")).toBe(false);
    expect(isPanelId(undefined)).toBe(false);
  });
});

describe("오른쪽 패널(안내와 선택한 격자)", () => {
  it("선택한 격자를 열면 안내는 닫히고, 안내를 열면 선택한 격자가 닫힌다", () => {
    const info = openPanel(initialPanelState, "info", true);
    const cell = openPanel(info, "cell", true);
    expect(resolveOpen(cell, true)).toEqual({ layers: true, info: false, cell: true, zone: false });
    expect(resolveOpen(openPanel(cell, "info", true), true)).toEqual({ layers: true, info: true, cell: false, zone: false });
  });

  it("버튼으로 열 때도 같은 쪽 패널은 닫힌다", () => {
    const cell = openPanel(initialPanelState, "cell", true);
    expect(resolveOpen(togglePanel(cell, "info", true), true)).toEqual({ layers: true, info: true, cell: false, zone: false });
  });

  it("좁은 화면에서는 선택한 격자를 열면 다른 패널이 모두 닫히고, 닫으면 아무것도 다시 열리지 않는다", () => {
    const layers = togglePanel(initialPanelState, "layers", false);
    const cell = openPanel(layers, "cell", false);
    expect(resolveOpen(cell, false)).toEqual({ layers: false, info: false, cell: true, zone: false });
    expect(resolveOpen(closePanel(cell, "cell"), false)).toEqual({ layers: false, info: false, cell: false, zone: false });
  });

  it("상태에 둘 다 열려 있으면 나중에 연 쪽만 보인다", () => {
    const state: PanelState = { layers: null, info: true, cell: true, zone: null, lastOpened: "cell" };
    expect(resolveOpen(state, true)).toEqual({ layers: true, info: false, cell: true, zone: false });
    expect(resolveOpen({ ...state, lastOpened: "info" }, true)).toEqual({ layers: true, info: true, cell: false, zone: false });
  });

  it("좁은 화면의 Esc는 열려 있는 선택한 격자 패널을 닫는다", () => {
    expect(topOverlay(openPanel(initialPanelState, "cell", false), false)).toBe("cell");
  });
});

describe("개발 구역 패널", () => {
  const openOf = (state: PanelState, docked = true) => resolveOpen(state, docked);

  it("처음에는 닫혀 있고 패널 이름으로 알아본다", () => {
    expect(openOf(initialPanelState).zone).toBe(false);
    expect(isPanelId("zone")).toBe(true);
  });

  it("넓은 화면에서 오른쪽 패널(안내, 선택한 격자, 개발 구역)은 한 번에 하나만 열리고 레이어는 그대로다", () => {
    const info = openPanel(initialPanelState, "info", true);
    const zone = openPanel(info, "zone", true);
    expect(openOf(zone)).toEqual({ layers: true, info: false, cell: false, zone: true });

    const cell = openPanel(zone, "cell", true);
    expect(openOf(cell)).toEqual({ layers: true, info: false, cell: true, zone: false });

    const back = togglePanel(cell, "zone", true);
    expect(openOf(back)).toEqual({ layers: true, info: false, cell: false, zone: true });
    expect(openOf(togglePanel(back, "zone", true)).zone).toBe(false);
  });

  it("좁은 화면에서는 다른 패널이 모두 닫히고, Esc가 이 패널을 닫는다", () => {
    const layers = openPanel(initialPanelState, "layers", false);
    const zone = openPanel(layers, "zone", false);

    expect(openOf(zone, false)).toEqual({ layers: false, info: false, cell: false, zone: true });
    expect(topOverlay(zone, false)).toBe("zone");
    expect(topOverlay(zone, true)).toBeNull();
  });

  it("넓은 화면에서 연 것이 좁아진 화면에 겹치면 나중에 연 쪽만 남긴다", () => {
    const state: PanelState = { layers: true, info: null, cell: null, zone: true, lastOpened: "zone" };

    expect(openOf(state, false)).toEqual({ layers: false, info: false, cell: false, zone: true });
  });
});
