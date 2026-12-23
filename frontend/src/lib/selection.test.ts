import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/lib/api";
import { ApiError, getCell, getCellAt, type CellDetail } from "@/lib/api";
import { resolveOpen } from "@/lib/panels";
import { clearSelection, retrySelection, selectCell } from "@/lib/selection";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeCell } from "@/test-utils/api-fixtures";
import { installMatchMedia } from "@/test-utils/match-media";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof Api>()),
  getCell: vi.fn(),
  getCellAt: vi.fn(),
}));

const POINT = { lon: 129.3, lat: 35.9 };
const selection = () => useMapStore.getState().selection;
const open = (docked = true) => resolveOpen(useMapStore.getState().panels, docked);

/** 나중에 값을 넣어 끝낼 수 있는 요청 */
function pending(): { promise: Promise<CellDetail>; resolve: (cell: CellDetail) => void; reject: (error: unknown) => void } {
  let resolve: (cell: CellDetail) => void = () => undefined;
  let reject: (error: unknown) => void = () => undefined;
  const promise = new Promise<CellDetail>((done, fail) => {
    resolve = done;
    reject = fail;
  });
  return { promise, resolve, reject };
}

beforeEach(() => {
  clearSelection();
  useMapStore.setState(initialMapState);
  vi.mocked(getCell).mockReset();
  vi.mocked(getCellAt).mockReset();
  installMatchMedia(1440);
});

describe("selectCell", () => {
  it("좌표로 고르면 바로 패널을 열고 불러오는 중이다가, 받은 격자를 담는다", async () => {
    const cell = makeCell();
    vi.mocked(getCellAt).mockResolvedValue(cell);

    const done = selectCell(POINT);
    expect(selection()).toEqual({ status: "loading", target: POINT });
    expect(open().cell).toBe(true);
    await done;

    expect(getCellAt).toHaveBeenCalledWith(POINT, { signal: expect.any(AbortSignal) });
    expect(selection()).toEqual({ status: "ready", target: POINT, cell });
  });

  it("격자 ID로도 고른다", async () => {
    vi.mocked(getCell).mockResolvedValue(makeCell());
    await selectCell("100m_E1000000_N1700000");
    expect(getCell).toHaveBeenCalledWith("100m_E1000000_N1700000", { signal: expect.any(AbortSignal) });
    expect(selection().status).toBe("ready");
  });

  it("연달아 누르면 앞 요청을 취소하고 마지막에 누른 것만 반영한다", async () => {
    const first = pending();
    const second = pending();
    vi.mocked(getCellAt).mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);

    const one = selectCell(POINT);
    const two = selectCell({ lon: 129.4, lat: 35.8 });
    const firstSignal = vi.mocked(getCellAt).mock.calls[0]?.[1]?.signal;
    expect(firstSignal?.aborted).toBe(true);

    second.resolve(makeCell({ cell_id: "100m_E2000000_N1700000" }));
    await two;
    first.resolve(makeCell());
    await one;

    expect(selection()).toMatchObject({ status: "ready", cell: { cell_id: "100m_E2000000_N1700000" } });
  });

  it.each([
    ["water_cell", "수면이라 분석하지 않은 위치입니다."],
    ["outside_study_area", "경주시 밖의 위치입니다."],
    ["cell_not_found", "없는 격자입니다."],
  ])("%s는 오류가 아니라 서버의 안내로 보인다", async (code, message) => {
    vi.mocked(getCellAt).mockRejectedValue(new ApiError("server", message, { status: 404, code }));
    await selectCell(POINT);
    expect(selection()).toEqual({ status: "notice", target: POINT, message });
  });

  it("통신 오류는 다시 시도할 수 있다", async () => {
    vi.mocked(getCellAt)
      .mockRejectedValueOnce(new ApiError("network", "서버에 연결하지 못했습니다."))
      .mockResolvedValueOnce(makeCell());

    await selectCell(POINT);
    expect(selection()).toEqual({ status: "error", target: POINT, message: "서버에 연결하지 못했습니다." });

    await retrySelection();
    expect(getCellAt).toHaveBeenLastCalledWith(POINT, expect.anything());
    expect(selection().status).toBe("ready");
  });

  it("오류가 아니면 다시 시도는 아무것도 하지 않는다", async () => {
    await retrySelection();
    expect(getCellAt).not.toHaveBeenCalled();
  });

  it("좁은 화면에서는 다른 패널을 닫고 연다", async () => {
    installMatchMedia(390);
    useMapStore.getState().togglePanel("layers", false);
    vi.mocked(getCellAt).mockResolvedValue(makeCell());

    await selectCell(POINT);

    expect(open(false)).toEqual({ layers: false, info: false, cell: true, zone: false });
  });

  it("알 수 없는 실패도 오류로 보이고 좌표를 콘솔에 남기지 않는다", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    vi.mocked(getCellAt).mockRejectedValue(new Error(`좌표 ${POINT.lon}`));

    await selectCell(POINT);

    expect(selection()).toMatchObject({ status: "error" });
    expect(JSON.stringify(log.mock.calls)).not.toContain(String(POINT.lon));
  });
});

describe("clearSelection", () => {
  it("선택을 풀고 패널을 닫으며, 진행 중인 요청의 답을 버린다", async () => {
    const request = pending();
    vi.mocked(getCellAt).mockReturnValue(request.promise);
    const done = selectCell(POINT);

    clearSelection();
    request.resolve(makeCell());
    await done;

    expect(selection()).toEqual({ status: "none" });
    expect(open().cell).toBe(false);
  });
});
