import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_REPORTS, REPORT_KEY_PREFIX, readReport, reportIdFromHash } from "@/lib/report/handoff";
import { reportMessages } from "@/lib/report/messages.ko";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { SQUARE } from "@/lib/zone/testing";
import { makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { ReportLink } from "./report-link";

const input: ZoneReportInput = {
  zone: { name: "시험 구역 1", geometry: SQUARE },
  request: { name: "시험 구역 1", geometry: SQUARE, conditions: { development_type: "housing" } },
  analysis: makeZoneAnalysis(),
};

const link = () => screen.getByRole("link", { name: reportMessages.link.label });
const reportKeys = () => Object.keys(window.localStorage).filter((key) => key.startsWith(REPORT_KEY_PREFIX));

/** 링크의 주소가 가리키는 저장 자료 */
function savedFromHref() {
  const href = link().getAttribute("href") ?? "";
  return readReport(window.localStorage, reportIdFromHash(href.slice(href.indexOf("#"))));
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("보고서 보기 링크", () => {
  it("새 탭으로 여는 링크이고, 누르기 전에는 아무것도 저장하지 않는다", () => {
    render(<ReportLink input={input} />);

    expect(link()).toHaveAttribute("target", "_blank");
    expect(link()).toHaveAttribute("href", "/report/");
    expect(reportKeys()).toEqual([]);
  });

  it.each<[string, (element: HTMLElement) => boolean]>([
    ["누르면", (element) => fireEvent.click(element)],
    ["가운데 단추로 누르면", (element) => fireEvent(element, new MouseEvent("auxclick", { bubbles: true, cancelable: true, button: 1 }))],
    ["오른쪽 메뉴를 열면", (element) => fireEvent.contextMenu(element)],
  ])("%s 자료를 저장하고 무작위 8자리 주소를 단다", (_, press) => {
    render(<ReportLink input={input} />);

    const notPrevented = press(link());

    expect(notPrevented).toBe(true);
    expect(link().getAttribute("href")).toMatch(/^\/report\/#[a-z2-7]{8}$/);
    expect(savedFromHref()).toMatchObject({ status: "ready", input });
  });

  it("주소에는 좌표, 격자 ID, 구역 이름이 없다", () => {
    render(<ReportLink input={input} />);

    fireEvent.click(link());

    const href = link().getAttribute("href") ?? "";
    for (const secret of ["129", "35.9", input.zone.name, input.analysis.inside.risk.max_cell_id]) {
      expect(href).not.toContain(secret);
    }
  });

  it("오른쪽 단추의 뒤따르는 누름은 다시 저장하지 않는다", () => {
    render(<ReportLink input={input} />);

    fireEvent(link(), new MouseEvent("auxclick", { bubbles: true, cancelable: true, button: 2 }));

    expect(reportKeys()).toEqual([]);
  });

  it("여러 번 눌러도 최근 5건만 남는다", () => {
    render(<ReportLink input={input} />);

    for (let count = 0; count < MAX_REPORTS + 3; count += 1) fireEvent.click(link());

    expect(reportKeys()).toHaveLength(MAX_REPORTS);
    expect(savedFromHref().status).toBe("ready");
  });

  it("분석 결과가 바뀌면 예전 보고서 주소를 남기지 않는다", () => {
    const { rerender } = render(<ReportLink input={input} />);
    fireEvent.click(link());

    rerender(<ReportLink input={{ ...input, analysis: makeZoneAnalysis() }} />);

    expect(link()).toHaveAttribute("href", "/report/");
  });

  it("저장하지 못하면 이동을 막고 이유를 알린다. 다시 되면 알림을 지운다", () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("full", "QuotaExceededError");
    });
    render(<ReportLink input={input} />);

    expect(fireEvent.click(link())).toBe(false);

    expect(screen.getByRole("alert")).toHaveTextContent(reportMessages.link.saveFailed);
    expect(link()).toHaveAttribute("href", "/report/");

    setItem.mockRestore();
    expect(fireEvent.click(link())).toBe(true);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("저장소가 막혀 있어도 이동을 막고 알린다", () => {
    vi.spyOn(window, "localStorage", "get").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    render(<ReportLink input={input} />);

    expect(fireEvent.click(link())).toBe(false);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});
