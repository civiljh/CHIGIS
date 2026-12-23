import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/lib/api";
import { ApiError, getMeta } from "@/lib/api";
import { REPORT_KEY_PREFIX, saveReport } from "@/lib/report/handoff";
import { reportMessages } from "@/lib/report/messages.ko";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { SQUARE, deferred } from "@/lib/zone/testing";
import { makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { renderMapImage, type MapImage } from "./render-map-image";
import { ReportScreen } from "./report-screen";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof Api>();
  return { ...original, getMeta: vi.fn() };
});
// jsdom에는 WebGL이 없다. 지도 그림을 만드는 것은 render-map-image.test.ts에서 확인한다.
vi.mock("./render-map-image", () => ({ renderMapImage: vi.fn() }));

const PICTURE: MapImage = {
  status: "ready",
  src: "data:image/png;base64,AAAA",
  attribution: "지도 출처 시험",
  scale: { label: "200m", percent: 23.5 },
  basemapMissing: false,
  heritagePoints: false,
  boundary: false,
};

const CREATED = "2026-12-22T05:00:00.000Z";

const inputNamed = (name: string): ZoneReportInput => ({
  zone: { name, geometry: SQUARE },
  request: { name, geometry: SQUARE, conditions: { development_type: "housing" } },
  analysis: makeZoneAnalysis(),
});

/** 저장해 두고 주소의 해시로 연다. */
function open(id = "abcdefgh", name = "시험 구역 1") {
  saveReport(window.localStorage, id, inputNamed(name), CREATED);
  window.location.hash = `#${id}`;
  return render(<ReportScreen />);
}

const printButton = () => screen.getByRole("button", { name: reportMessages.screen.print });

beforeEach(() => {
  window.localStorage.clear();
  window.location.hash = "";
  document.title = "";
  vi.mocked(getMeta).mockReset().mockResolvedValue(makeMeta());
  vi.mocked(renderMapImage).mockReset().mockResolvedValue(PICTURE);
});

afterEach(() => {
  Reflect.deleteProperty(document, "fonts");
});

describe("자료가 없는 보고서 화면", () => {
  it.each(["", "#abcdefgh", "#../../x"])("주소의 해시가 %j면 지도로 돌아가는 안내를 보인다", (hash) => {
    window.location.hash = hash;

    render(<ReportScreen />);

    expect(screen.getByRole("heading", { name: reportMessages.screen.missingHeading })).toBeInTheDocument();
    expect(screen.getByText(reportMessages.screen.missingBody)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: reportMessages.screen.back })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("button", { name: reportMessages.screen.print })).not.toBeInTheDocument();
    expect(getMeta).not.toHaveBeenCalled();
  });

  it("저장한 자료가 깨졌으면 알린다", () => {
    window.localStorage.setItem(`${REPORT_KEY_PREFIX}abcdefgh`, "{");
    window.location.hash = "#abcdefgh";

    render(<ReportScreen />);

    expect(screen.getByRole("heading", { name: reportMessages.screen.brokenHeading })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: reportMessages.screen.back })).toBeInTheDocument();
  });
});

describe("보고서 화면", () => {
  it("문서를 보이고 문서 제목을 문서 이름과 만든 날짜로 한다", async () => {
    open();

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(reportMessages.documentName);
    expect(document.title).toBe("문화유산 사전 검토 보고서(초안) 2026-12-22");
    expect(await screen.findByText("시험용 출처 표기")).toBeInTheDocument();
    expect(getMeta).toHaveBeenCalledTimes(1);
  });

  it("나중에 다른 코드가 문서 제목을 다시 써도 만든 날짜를 붙인 제목으로 되돌린다", async () => {
    // Next는 화면이 뜬 뒤에도 화면 메타데이터의 제목(날짜 없음)을 다시 써 넣는다.
    const view = open();
    await screen.findByText("시험용 출처 표기");

    document.title = reportMessages.documentName;

    await waitFor(() => expect(document.title).toBe("문화유산 사전 검토 보고서(초안) 2026-12-22"));

    view.unmount();
    document.title = "지도";
    await Promise.resolve();
    expect(document.title).toBe("지도");
  });

  it("분석 정보를 받기 전에는 인쇄할 수 없다", async () => {
    const meta = deferred<Api.Meta>();
    vi.mocked(getMeta).mockReturnValue(meta.promise);
    open();

    expect(printButton()).toBeDisabled();
    expect(screen.getByText(reportMessages.screen.preparing)).toBeInTheDocument();

    await act(async () => meta.resolve(makeMeta()));

    expect(printButton()).toBeEnabled();
    expect(screen.queryByText(reportMessages.screen.preparing)).not.toBeInTheDocument();
  });

  it("지도 그림을 만드는 동안에는 인쇄할 수 없다", async () => {
    const picture = deferred<MapImage>();
    vi.mocked(renderMapImage).mockReturnValue(picture.promise);
    open();
    await screen.findByText("시험용 출처 표기");

    expect(printButton()).toBeDisabled();
    expect(screen.getByText(reportMessages.screen.preparing)).toBeInTheDocument();
    expect(screen.getByText(reportMessages.map.preparing)).toBeInTheDocument();

    await act(async () => picture.resolve(PICTURE));

    expect(printButton()).toBeEnabled();
    expect(screen.getByRole("img", { name: reportMessages.map.alt(false) })).toHaveAttribute("src", "data:image/png;base64,AAAA");
  });

  it("보고서의 구역과 분석한 주변 거리로 그림을 만들고, 화면을 떠나면 취소한다", async () => {
    const view = open();
    await screen.findByRole("img", { name: reportMessages.map.alt(false) });

    expect(renderMapImage).toHaveBeenCalledTimes(1);
    const [request, signal] = vi.mocked(renderMapImage).mock.calls[0]!;
    const { analysis } = inputNamed("시험 구역 1");
    expect(request).toEqual({ meta: makeMeta(), geometry: SQUARE, bounds: analysis.zone.bounds, bufferM: 500 });
    expect(signal.aborted).toBe(false);

    view.unmount();

    expect(signal.aborted).toBe(true);
  });

  it("그림을 만들다가 예상하지 못한 오류가 나도 인쇄할 수 있고 이유를 적는다", async () => {
    vi.mocked(renderMapImage).mockRejectedValue(new Error("예상 밖"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    open();

    const { unavailable, reasons } = reportMessages.map;
    expect(await screen.findByText(`${unavailable} ${reasons.load}`)).toBeInTheDocument();
    expect(printButton()).toBeEnabled();
  });

  it("분석 정보를 받지 못해도 문서는 보이고 인쇄할 수 있다", async () => {
    vi.mocked(getMeta).mockRejectedValue(new ApiError("network", "연결하지 못했습니다."));
    open();

    expect(await screen.findByText(reportMessages.screen.metaFailed)).toBeInTheDocument();
    expect(screen.getByText(reportMessages.sources.unavailable)).toBeInTheDocument();
    expect(screen.getByText(reportMessages.map.reasons.meta)).toBeInTheDocument();
    expect(renderMapImage).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: "위험도" })).toBeInTheDocument();
    expect(printButton()).toBeEnabled();
  });

  it("인쇄 단추는 글꼴을 받은 뒤 브라우저 인쇄를 연다", async () => {
    const ready = deferred<void>();
    const load = vi.fn().mockResolvedValue([]);
    Object.defineProperty(document, "fonts", { configurable: true, value: { load, ready: ready.promise } });
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    open();
    await screen.findByText("시험용 출처 표기");
    await waitFor(() => expect(printButton()).toBeEnabled());
    load.mockClear();

    fireEvent.click(printButton());
    await waitFor(() => expect(load).toHaveBeenCalled());

    expect(print).not.toHaveBeenCalled();
    const [font, text] = load.mock.calls[0] as [string, string];
    expect(font).toContain("IBM Plex Sans KR");
    expect(text).toContain(reportMessages.notLegal);

    await act(async () => ready.resolve());

    await waitFor(() => expect(print).toHaveBeenCalledTimes(1));
  });

  it("이 브라우저에서만 열린다는 안내는 인쇄하지 않는다", () => {
    open();

    expect(screen.getByText(reportMessages.screen.storageNote).closest(".print\\:hidden")).not.toBeNull();
    expect(printButton().closest(".print\\:hidden")).not.toBeNull();
  });

  it("주소의 해시가 바뀌면 그 보고서를 연다", async () => {
    saveReport(window.localStorage, "bbbbbbbb", inputNamed("두 번째 구역"), CREATED);
    open("aaaaaaaa", "첫 번째 구역");
    await screen.findByText("시험용 출처 표기");

    act(() => {
      window.location.hash = "#bbbbbbbb";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });

    expect(screen.getByText("두 번째 구역")).toBeInTheDocument();
    expect(screen.queryByText("첫 번째 구역")).not.toBeInTheDocument();
  });
});
