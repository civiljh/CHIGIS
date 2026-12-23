import { describe, expect, it, vi } from "vitest";
import { StudyAreaControl } from "@/lib/map/study-area-control";

function mount(onActivate: () => void) {
  const control = new StudyAreaControl({ label: "경주시 전체 보기", onActivate });
  const element = control.onAdd();
  document.body.append(element);
  return { control, element };
}

describe("StudyAreaControl", () => {
  it("이름이 붙은 버튼 하나를 만든다", () => {
    const { element } = mount(() => undefined);

    const button = element.querySelector("button");
    expect(button).not.toBeNull();
    expect(button?.getAttribute("aria-label")).toBe("경주시 전체 보기");
    expect(button?.title).toBe("경주시 전체 보기");
    expect(button?.type).toBe("button");
    expect(button?.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
  });

  it("MapLibre 컨트롤 묶음 모양을 따른다", () => {
    const { element } = mount(() => undefined);

    expect(element.classList.contains("maplibregl-ctrl")).toBe(true);
    expect(element.classList.contains("maplibregl-ctrl-group")).toBe(true);
  });

  it("누르면 콜백을 한 번 호출한다", () => {
    const onActivate = vi.fn();
    const { element } = mount(onActivate);

    element.querySelector("button")?.click();

    expect(onActivate).toHaveBeenCalledTimes(1);
  });

  it("제거하면 화면에서 사라지고 더는 콜백을 부르지 않는다", () => {
    const onActivate = vi.fn();
    const { control, element } = mount(onActivate);
    const button = element.querySelector("button");

    control.onRemove();
    button?.click();

    expect(element.isConnected).toBe(false);
    expect(onActivate).not.toHaveBeenCalled();
  });

  it("기본 위치는 오른쪽 위", () => {
    expect(new StudyAreaControl({ label: "x", onActivate: () => undefined }).getDefaultPosition()).toBe(
      "top-right",
    );
  });
});
