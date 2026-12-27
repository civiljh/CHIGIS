import { describe, expect, it, vi } from "vitest";
import { makeOldmapResult } from "@/lib/oldmap/testing";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { getOldmap } from "./oldmap";

const result = makeOldmapResult();
const serve = (body: unknown, init?: ResponseInit) => stubFetch({ "/api/v1/oldmap": () => jsonResponse(body, init) });

/** `a.b[0].c` 자리의 값을 바꾼 사본을 담은 응답 */
function broken(path: string, value: unknown) {
  const copy = structuredClone(result) as unknown as Record<string, unknown>;
  const steps = path.replaceAll("[", ".").replaceAll("]", "").split(".");
  const last = steps.pop()!;
  const holder = steps.reduce((node, step) => node[step] as Record<string, unknown>, copy);
  if (value === undefined) delete holder[last];
  else holder[last] = value;
  return { available: true, result: copy };
}

describe("GET /api/v1/oldmap", () => {
  it("결과를 받는다. 만들지 않았거나 없는 서버(404)는 available false다", async () => {
    serve({ available: true, result });
    await expect(getOldmap()).resolves.toEqual({ available: true, result });
    serve({ error: { code: "not_found", message: "없음", details: null } }, { status: 404 });
    await expect(getOldmap()).resolves.toEqual({ available: false, result: null });
    serve({ available: false, result: null });
    await expect(getOldmap()).resolves.toEqual({ available: false, result: null });
  });

  it("503이면 서버의 문장을 그대로 둔다", async () => {
    serve({ error: { code: "data_not_ready", message: "시험용 안내: 다시 만드세요.", details: null } }, { status: 503 });
    await expect(getOldmap()).rejects.toMatchObject({ kind: "server", code: "data_not_ready", message: "시험용 안내: 다시 만드세요." });
  });

  it.each([
    "schema_version",
    "cell_m",
    "classes[0].legend",
    "classes[0].cells",
    "classes[0].few_tests",
    "symbols[0].shown",
    "test.known.share",
    "test.sure.cells",
    "test.terrain_only",
    "test.most_common",
    "test.unread",
    "test.matrix",
    "test.levels[0].name",
    "sample.read",
    "sample.ambiguous",
    "sample.old[0].share",
    "sample.now[0].to[0].cells",
    "covers[0].name",
    "changes[0].cells",
    "land_tiles.sha256",
    "symbol_tiles.layer",
    "labels.expert_review",
    "model.name",
    "notes",
    "attribution",
    "license",
  ])("%s 항목이 없으면 형식 오류다", async (path) => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    serve(broken(path, undefined));
    await expect(getOldmap()).rejects.toMatchObject({ kind: "format" });
  });

  it.each([
    ["classes[0].id", "lake"],
    ["classes[0].id", "dry"],
    ["covers[1].id", "forest"],
    ["changes[1].id", 0],
    ["changes[1].id", 9],
    ["test.known.share", [1, 2]],
    ["test.matrix[0]", [1, 2, 3]],
    ["test.levels[0].level", 4],
    ["sample.now[0].to[0].cover", "sea"],
    ["labels.reader", "human"],
  ])("%s 값이 %j이면 형식 오류다", async (path, value) => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    serve(broken(path as string, value));
    await expect(getOldmap()).rejects.toMatchObject({ kind: "format" });
  });

  it("`available`과 `result`가 어긋나면 형식 오류다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    serve({ available: true, result: null });
    await expect(getOldmap()).rejects.toMatchObject({ kind: "format" });
  });
});
