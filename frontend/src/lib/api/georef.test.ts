import { afterEach, describe, expect, it, vi } from "vitest";
import { makeFitResult, makeGeorefResult, SHEET_IDS } from "@/lib/georef/testing";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { ApiError } from "./errors";
import { fitErrorPoint, fitGeoref, getGeoref, type FitRequest } from "./georef";

afterEach(() => vi.unstubAllGlobals());

const result = makeGeorefResult();
const serve = (body: unknown, init?: ResponseInit) => stubFetch({ "/api/v1/georef": () => jsonResponse(body, init) });
const caught = (promise: Promise<unknown>) => promise.then(() => null, (error: unknown) => error as ApiError);

/** `result`의 한 곳(`a.b[0].c`)을 바꾼 복사본 */
function changed(path: string, change: (holder: Record<string, unknown>, key: string) => void): unknown {
  const copy = structuredClone(result) as unknown as Record<string, unknown>;
  const keys = path.split(/[.[\]]+/).filter(Boolean);
  const last = keys.pop()!;
  const holder = keys.reduce((at, key) => at[key] as Record<string, unknown>, copy);
  change(holder, last);
  return { available: true, result: copy };
}

describe("GET /api/v1/georef", () => {
  it("결과를 받는다. 만들지 않은 서버(404)는 available false다", async () => {
    serve({ available: true, result });
    await expect(getGeoref()).resolves.toEqual({ available: true, result });
    serve({ error: { code: "not_found", message: "없음", details: null } }, { status: 404 });
    await expect(getGeoref()).resolves.toEqual({ available: false, result: null });
    serve({ available: false, result: null });
    await expect(getGeoref()).resolves.toEqual({ available: false, result: null });
  });

  it("503이면 서버의 문장을 그대로 둔다", async () => {
    serve({ error: { code: "data_not_ready", message: "맞춤 결과 파일이 맞지 않습니다.", details: null } }, { status: 503 });
    await expect(getGeoref()).rejects.toMatchObject({ kind: "server", code: "data_not_ready", message: "맞춤 결과 파일이 맞지 않습니다." });
  });

  const FIELDS = [
    "schema_version",
    "title",
    "settings.window_m",
    "settings.step_m",
    "settings.search_m",
    "settings.min_contrast",
    "settings.min_ratio",
    "settings.block_px",
    "settings.exclusion_px",
    "sheets[0].id",
    "sheets[0].name",
    "sheets[0].name_ko",
    "sheets[0].windows",
    "sheets[0].used",
    "sheets[0].outline",
    "points[0].id",
    "points[0].sheet",
    "points[0].pixel",
    "points[0].old",
    "points[0].target",
    "points[0].contrast",
    "points[0].used",
    "points[0].reason",
    "points[0].residual",
    "transforms[0].id",
    "transforms[0].name",
    "transforms[0].overall",
    "transforms[0].sheets",
    "trial.transform",
    "trial.name",
    "verification.clear.points",
    "verification.clear.blocks",
    "verification.clear.now.median_m",
    "verification.clear.trial.p90_m",
    "verification.all.change.low_m",
    "verification.better",
    "verification.statement",
    "verification.note",
    "summits[0].sheet",
    "summits[0].printed_m",
    "summits[0].old",
    "summits[0].target",
    "summits[0].clear",
    "summits[0].now_m",
    "summits[0].trial_m",
    "error_map.cell_m",
    "error_map.unknown_beyond_m",
    "error_map.cells[0].corners",
    "error_map.cells[0].now_m",
    "error_map.cells[0].trial_m",
    "tiles.sha256",
    "tiles.size_bytes",
    "tiles.count",
    "tiles.min_zoom",
    "tiles.max_zoom",
    "tiles.tile_size",
    "tiles.bounds",
    "notes",
    "attribution",
    "license",
  ];

  it.each(FIELDS)("%s가 없으면 형식 오류다", async (path) => {
    serve(
      changed(path, (holder, key) => {
        delete holder[key];
      }),
    );
    await expect(getGeoref()).rejects.toMatchObject({ kind: "format" });
  });

  it.each([
    ["모르는 변환", "transforms[0].id", "warp"],
    ["모르는 까닭", "points[4].reason", "why"],
    ["길이가 셋인 좌표", "points[0].old", [129, 35, 0]],
    ["길이가 하나인 어긋남", "points[0].residual", [1]],
    ["모서리가 셋인 도곽", "sheets[0].outline", [[129, 36], [129.1, 36], [129.1, 35.9]]],
    ["목록에 없는 도엽의 점", "points[0].sheet", "다른 도엽"],
    ["목록에 없는 도엽의 확인 지점", "summits[0].sheet", "다른 도엽"],
    ["모르는 형식 버전", "schema_version", 2],
    ["일곱 가운데 겹친 변환", "transforms[1].id", "corners"],
  ])("%s은 형식 오류다", async (_, path, value) => {
    serve(
      changed(path, (holder, key) => {
        holder[key] = value;
      }),
    );
    await expect(getGeoref()).rejects.toMatchObject({ kind: "format" });
  });

  it("available과 result가 어긋나면 형식 오류다", async () => {
    serve({ available: true, result: null });
    await expect(getGeoref()).rejects.toMatchObject({ kind: "format" });
    serve({ available: false, result });
    await expect(getGeoref()).rejects.toMatchObject({ kind: "format" });
  });
});

describe("POST /api/v1/georef/fit", () => {
  const body: FitRequest = {
    sheet: SHEET_IDS[0],
    transform: "tps",
    points: [
      { old: [129.1, 35.9], target: [129.1001, 35.9001] },
      { old: [129.12, 35.9], target: [129.1202, 35.9] },
    ],
  };
  const answer = (change: Record<string, unknown> = {}) =>
    stubFetch({ "/api/v1/georef/fit": () => jsonResponse({ ...makeFitResult(body), ...change }) });

  it("고친 점을 보내고 답을 받는다", async () => {
    const fetchMock = answer();
    await expect(fitGeoref(body)).resolves.toMatchObject({ sheet: body.sheet, transform: "tps", best: "tps" });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/georef/fit");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual(body);
  });

  const fit = makeFitResult(body);
  it.each([
    ["다른 도엽", { sheet: SHEET_IDS[1] }],
    ["다른 변환", { transform: "affine" }],
    ["점의 수가 다름", { points: fit.points.slice(1) }],
    ["변환이 여섯", { transforms: fit.transforms.slice(1) }],
    ["겹친 변환", { transforms: [fit.transforms[0], ...fit.transforms.slice(0, 6)] }],
    ["칸의 좌표가 없음", { grid: [{ to: null }] }],
    ["점의 화소가 없음", { points: [{ residual: null, fitted: null }, fit.points[1]] }],
  ])("보낸 것과 맞지 않는 답(%s)은 형식 오류다", async (_, change) => {
    answer(change);
    await expect(fitGeoref(body)).rejects.toMatchObject({ kind: "format" });
  });

  it("422의 details.point로 문제 있는 점을 찾는다", async () => {
    const error = (details: unknown, code = "georef_target_too_far") =>
      jsonResponse({ error: { code, message: "2km보다 멉니다.", details } }, { status: 422 });
    stubFetch({ "/api/v1/georef/fit": () => error({ point: 1 }) });
    const rejected = await caught(fitGeoref(body));
    expect(rejected).toMatchObject({ kind: "server", message: "2km보다 멉니다." });
    expect(fitErrorPoint(rejected)).toBe(1);

    for (const details of [null, {}, { point: -1 }, { point: 1.5 }, { point: "1" }]) {
      stubFetch({ "/api/v1/georef/fit": () => error(details, "validation_error") });
      expect(fitErrorPoint(await caught(fitGeoref(body)))).toBeNull();
    }
    expect(fitErrorPoint(new Error("다른 오류"))).toBeNull();
    expect(fitErrorPoint(new ApiError("network", "연결할 수 없습니다.", { details: { point: 0 } }))).toBeNull();
  });
});
