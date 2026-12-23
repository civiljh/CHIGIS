import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BasemapNotice } from "@/components/basemap-notice";
import { messages } from "@/lib/messages.ko";
import { initialMapState, useMapStore } from "@/lib/store";

beforeEach(() => {
  useMapStore.setState(initialMapState);
});

describe("배경지도 안내", () => {
  it("연결이 되는 동안(loading·ready)에는 문구가 없다", () => {
    const { rerender } = render(<BasemapNotice onRetry={vi.fn()} />);
    expect(screen.queryByText(messages.basemapNotice.text)).not.toBeInTheDocument();

    act(() => useMapStore.getState().setPhase("ready"));
    rerender(<BasemapNotice onRetry={vi.fn()} />);

    expect(screen.queryByText(messages.basemapNotice.text)).not.toBeInTheDocument();
  });

  it("알림 영역(role=status)은 항상 있어서, 나타나는 문구를 스크린 리더가 읽는다", () => {
    render(<BasemapNotice onRetry={vi.fn()} />);
    const region = screen.getByRole("status");
    expect(region).toBeEmptyDOMElement();

    act(() => useMapStore.getState().setPhase("fallback"));

    expect(screen.getByRole("status")).toBe(region);
    expect(region).toHaveTextContent(
      "배경지도 서버에 연결할 수 없어 기본 배경으로 표시합니다. 분석 기능은 그대로 사용할 수 있습니다.",
    );
  });

  it("fallback일 때 안내와 다시 시도 버튼을 보인다", () => {
    useMapStore.setState({ phase: "fallback" });

    render(<BasemapNotice onRetry={vi.fn()} />);

    expect(screen.getByText(messages.basemapNotice.text)).toBeVisible();
    expect(screen.getByRole("button", { name: "다시 시도" })).toBeEnabled();
  });

  it("다시 시도 버튼이 onRetry를 부른다", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    useMapStore.setState({ phase: "fallback" });
    render(<BasemapNotice onRetry={onRetry} />);

    await user.click(screen.getByRole("button", { name: "다시 시도" }));

    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("확인하는 동안에는 버튼이 잠기고 '확인 중'으로 바뀐다", () => {
    useMapStore.setState({ phase: "fallback", retrying: true });

    render(<BasemapNotice onRetry={vi.fn()} />);

    const button = screen.getByRole("button", { name: "확인 중" });
    expect(button).toBeDisabled();
    expect(screen.queryByRole("button", { name: "다시 시도" })).not.toBeInTheDocument();
  });

  it("다시 시도가 실패하면 그 사실을 덧붙이고, 새로 시도하는 동안은 숨긴다", () => {
    useMapStore.setState({ phase: "fallback", retryFailed: true });
    render(<BasemapNotice onRetry={vi.fn()} />);
    expect(screen.getByText(messages.basemapNotice.retryFailed)).toBeInTheDocument();

    act(() => useMapStore.getState().setRetrying(true));

    expect(screen.queryByText(messages.basemapNotice.retryFailed)).not.toBeInTheDocument();
    expect(useMapStore.getState().retryFailed).toBe(false);
  });

  it("복구되어 fallback이 끝나면 안내가 사라진다", () => {
    useMapStore.setState({ phase: "fallback" });
    render(<BasemapNotice onRetry={vi.fn()} />);

    act(() => useMapStore.getState().setPhase("ready"));

    expect(screen.queryByText(messages.basemapNotice.text)).not.toBeInTheDocument();
  });
});
