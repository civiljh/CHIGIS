import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/lib/api";
import { ApiError, getMeta, type Meta } from "@/lib/api";
import { cancelMetaLoad, loadMeta, openMeta } from "@/lib/meta-loader";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeMeta } from "@/test-utils/api-fixtures";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof Api>()),
  getMeta: vi.fn(),
}));

const metaState = () => useMapStore.getState().metaState;

beforeEach(() => {
  useMapStore.setState(initialMapState);
  vi.mocked(getMeta).mockReset();
});

describe("loadMeta", () => {
  it("불러오는 중을 알리고, 받으면 그대로 둔다", async () => {
    const meta = makeMeta();
    vi.mocked(getMeta).mockResolvedValue(meta);

    const loading = loadMeta();
    expect(metaState()).toEqual({ status: "loading" });
    await loading;

    expect(metaState()).toEqual({ status: "ready", meta });
  });

  it.each([
    [
      "분석 결과가 아직 없으면 서버의 안내문을 그대로 쓴다",
      new ApiError("server", "분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.", { status: 503, code: "data_not_ready" }),
      { kind: "not_ready", message: "분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요." },
    ],
    [
      "연결하지 못하면",
      new ApiError("network", "서버에 연결하지 못했습니다."),
      { kind: "network", message: "서버에 연결하지 못했습니다." },
    ],
    [
      "시간이 넘으면",
      new ApiError("timeout", "서버의 응답이 늦어 기다리기를 멈췄습니다."),
      { kind: "network", message: "서버의 응답이 늦어 기다리기를 멈췄습니다." },
    ],
    [
      "형식이 다르면",
      new ApiError("format", "서버가 보낸 결과의 형식이 달라 표시하지 못했습니다.", { path: "metrics" }),
      { kind: "format", message: "서버가 보낸 결과의 형식이 달라 표시하지 못했습니다." },
    ],
    [
      "서버가 그 밖의 오류로 답하면",
      new ApiError("server", "서버 내부 오류입니다.", { status: 500, code: "internal_error" }),
      { kind: "server", message: "서버 내부 오류입니다." },
    ],
  ])("%s", async (_name, error, expected) => {
    vi.mocked(getMeta).mockRejectedValue(error);
    await loadMeta();
    expect(metaState()).toEqual({ status: "error", ...expected });
  });

  it("다시 부르면 앞 요청을 취소하고 늦게 온 답을 버린다", async () => {
    let resolveFirst: (meta: Meta) => void = () => undefined;
    let firstSignal: AbortSignal | undefined;
    vi.mocked(getMeta)
      .mockImplementationOnce((options) => {
        firstSignal = options?.signal;
        return new Promise((resolve) => (resolveFirst = resolve));
      })
      .mockRejectedValueOnce(new ApiError("network", "연결 실패"));

    const first = loadMeta();
    await loadMeta();
    resolveFirst(makeMeta());
    await first;

    expect(firstSignal?.aborted).toBe(true);
    expect(metaState()).toMatchObject({ status: "error", kind: "network" });
  });

  it("그만두면 늦게 온 답을 버린다", async () => {
    vi.mocked(getMeta).mockResolvedValue(makeMeta());
    const loading = loadMeta();
    cancelMetaLoad();
    await loading;
    expect(metaState()).toEqual({ status: "loading" });
  });
});

describe("openMeta", () => {
  it("처음에는 불러오는 중을 알리며 받는다", async () => {
    vi.mocked(getMeta).mockResolvedValue(makeMeta());

    const opening = openMeta();
    expect(metaState()).toEqual({ status: "loading" });
    await opening;

    expect(metaState().status).toBe("ready");
  });

  it("다녀온 것이면 받아 둔 것을 둔 채 다시 받고, 받지 못해도 그대로다", async () => {
    const meta = makeMeta();
    vi.mocked(getMeta).mockResolvedValue(meta);
    await openMeta();
    vi.mocked(getMeta).mockRejectedValue(new ApiError("network", "서버에 연결하지 못했습니다."));

    const opening = openMeta();
    expect(metaState()).toEqual({ status: "ready", meta });
    await opening;

    expect(metaState()).toEqual({ status: "ready", meta });
    expect(getMeta).toHaveBeenCalledTimes(2);
  });
});
