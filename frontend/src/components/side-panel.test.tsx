import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SidePanel } from "@/components/side-panel";

const panel = (scrollFocusable: boolean) => (
  <SidePanel
    id="zone"
    side="right"
    title="개발 구역"
    open
    explicit
    onClose={() => undefined}
    scrollFocusable={scrollFocusable}
  >
    <p>내용</p>
  </SidePanel>
);

const content = () => screen.getByText("내용").parentElement!;

describe("SidePanel의 내용 영역", () => {
  it("평소에는 초점을 받지 않아 Tab 순서가 그대로다", () => {
    render(panel(false));

    expect(content()).not.toHaveAttribute("tabindex");
    expect(screen.queryByRole("group")).not.toBeInTheDocument();
  });

  it("scrollFocusable이면 제목 이름을 가진 묶음으로 초점을 받고, 풀면 되돌아간다", () => {
    const { rerender } = render(panel(true));

    expect(screen.getByRole("group", { name: "개발 구역" })).toBe(content());
    expect(content()).toHaveAttribute("tabindex", "0");

    rerender(panel(false));

    expect(content()).not.toHaveAttribute("tabindex");
    expect(content()).not.toHaveAttribute("role");
  });
});

describe("SidePanel의 보던 자리", () => {
  it("화면을 다녀와 다시 만들어도 스크롤한 자리에 있다", () => {
    const first = render(panel(false));
    content().scrollTop = 120;
    fireEvent.scroll(content());
    first.unmount();

    render(panel(false));

    expect(content().scrollTop).toBe(120);
  });
});
