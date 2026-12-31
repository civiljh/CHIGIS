import "@/test-utils/trailing-slash";
import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { ScreenHeader } from "@/components/screens/screen-header";
import { resetFeatures } from "@/lib/features/use-feature";
import { stubFetch } from "@/test-utils/fetch";

beforeEach(() => {
  resetFeatures();
  stubFetch({});
});

async function renderHeader(props: Partial<React.ComponentProps<typeof ScreenHeader>> = {}) {
  const view = render(<ScreenHeader back="지도로 돌아가기" title="시험 화면" current="/quality/" {...props} />);
  await act(async () => undefined);
  return view;
}

describe("다른 화면들의 공통 머리글", () => {
  it("지도로 돌아가는 링크, 메뉴, 언어 스위치, 제목의 차례다", async () => {
    await renderHeader();

    const back = screen.getByRole("link", { name: "지도로 돌아가기" });
    const menu = screen.getByRole("button", { name: "다른 화면" });
    const language = screen.getByRole("switch");
    const title = screen.getByRole("heading", { level: 1, name: "시험 화면" });
    expect(back).toHaveAttribute("href", "/");
    for (const [before, after] of [
      [back, menu],
      [menu, language],
      [language, title],
    ] as const) {
      expect(before.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });

  it("인쇄에서 링크 줄을 빼라고 하면 그 줄에만 표시를 한다. 제목은 남는다", async () => {
    await renderHeader({ hideLinksInPrint: true });

    const row = screen.getByRole("link", { name: "지도로 돌아가기" }).parentElement!;
    expect(row).toHaveClass("print:hidden");
    expect(screen.getByRole("heading", { level: 1 }).closest(".print\\:hidden")).toBeNull();
  });

  it("인쇄하는 동안에는 메뉴를 그리지 않는다. 돌아가는 링크와 언어 스위치는 남는다", async () => {
    const view = await renderHeader({ hideLinksInPrint: true, printing: true });

    expect(screen.queryByRole("button", { name: "다른 화면" })).not.toBeInTheDocument();
    expect(view.container.querySelector("[aria-expanded]")).toBeNull();
    expect(screen.getByRole("link", { name: "지도로 돌아가기" })).toBeInTheDocument();
    expect(screen.getByRole("switch")).toBeInTheDocument();
  });

  it("빼라고 하지 않으면 링크 줄은 인쇄에 남고 메뉴만 빠진다", async () => {
    await renderHeader();

    expect(screen.getByRole("link", { name: "지도로 돌아가기" }).parentElement).not.toHaveClass("print:hidden");
    expect(screen.getByRole("button", { name: "다른 화면" }).parentElement).toHaveClass("print:hidden");
  });
});
