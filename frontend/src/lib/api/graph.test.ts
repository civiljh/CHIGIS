import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { getGraph } from "@/lib/api/graph";
import { makeGraphResult } from "@/lib/graph/testing";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const ROUTE = "/api/v1/graph";
const answer = (body: unknown, init: ResponseInit = {}) => stubFetch({ [ROUTE]: () => jsonResponse(body, init) });

const failure = async (promise: Promise<unknown>): Promise<ApiError> => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const error = await promise.then(
    () => null,
    (caught: unknown) => caught,
  );
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
};

describe("관계 그래프 받기", () => {
  it("문서의 결과를 그대로 돌려준다", async () => {
    const result = makeGraphResult();
    answer({ available: true, result });
    await expect(getGraph()).resolves.toEqual({ available: true, result });
  });

  it("만들지 않았다는 답과 이 주소를 모르는 서버의 답은 available=false다", async () => {
    answer({ available: false, result: null });
    await expect(getGraph()).resolves.toEqual({ available: false, result: null });

    answer({ error: { code: "not_found", message: "없음", details: null } }, { status: 404 });
    await expect(getGraph()).resolves.toEqual({ available: false, result: null });

    stubFetch({ [ROUTE]: () => new Response("<!doctype html>", { status: 200 }) });
    await expect(getGraph()).resolves.toEqual({ available: false, result: null });
  });

  it("결과를 쓸 수 없으면 서버의 문장과 코드를 담은 오류다", async () => {
    answer({ error: { code: "data_not_ready", message: "시험용 안내 문장입니다.", details: null } }, { status: 503 });
    const error = await failure(getGraph());
    expect(error).toMatchObject({ kind: "server", status: 503, code: "data_not_ready", message: "시험용 안내 문장입니다." });
  });

  it("연결하지 못하면 network 오류다", async () => {
    stubFetch({});
    expect(await failure(getGraph())).toMatchObject({ kind: "network" });
  });

  it("available과 result가 어긋나면 형식 오류다", async () => {
    answer({ available: true, result: null });
    expect(await failure(getGraph())).toMatchObject({ kind: "format", path: "result" });

    answer({ available: false, result: makeGraphResult() });
    expect(await failure(getGraph())).toMatchObject({ kind: "format", path: "result" });
  });

  /** 형식이 다른 값을 넣을 때 이 값이면 그 항목을 지운다. */
  const MISSING = Symbol("missing");
  type Key = string | number;
  const changes: readonly (readonly [name: string, keys: readonly Key[], value: unknown, path: string])[] = [
    ["판", ["schema_version"], 2, "result.schema_version"],
    ["만든 날짜", ["created_at"], "어제", "result.created_at"],
    ["분석 ID", ["analysis_id"], 1, "result.analysis_id"],
    ["사전의 판", ["inputs", "dictionary_version"], "1", "result.inputs.dictionary_version"],
    ["입력 해시", ["inputs", "context_sha256"], MISSING, "result.inputs.context_sha256"],
    ["계산 방법", ["spatial", "method"], "sql", "result.spatial.method"],
    ["확인 여부", ["spatial", "verified"], "yes", "result.spatial.verified"],
    ["PostGIS 판", ["spatial", "postgis_version"], 3, "result.spatial.postgis_version"],
    ["기준 거리", ["spatial", "near_distance_m"], null, "result.spatial.near_distance_m"],
    ["유산 코드", ["heritage", 0, "code"], null, "result.heritage[0].code"],
    ["유산 이름", ["heritage", 0, "name"], 3, "result.heritage[0].name"],
    ["지정 종류", ["heritage", 0, "designation"], null, "result.heritage[0].designation"],
    ["유형", ["heritage", 0, "type"], "temple", "result.heritage[0].type"],
    ["시대(빠짐)", ["heritage", 0, "era"], MISSING, "result.heritage[0].era"],
    ["경도", ["heritage", 0, "lon"], "129", "result.heritage[0].lon"],
    ["위도", ["heritage", 0, "lat"], null, "result.heritage[0].lat"],
    ["옮김", ["heritage", 0, "relocated"], 0, "result.heritage[0].relocated"],
    ["이름 ID", ["entities", 0, "id"], 1, "result.entities[0].id"],
    ["이름 종류", ["entities", 0, "kind"], "king", "result.entities[0].kind"],
    ["신분", ["entities", 0, "role"], 1, "result.entities[0].role"],
    ["즉위한 해", ["entities", 0, "reign_start"], 1.5, "result.entities[0].reign_start"],
    ["경주 여부", ["entities", 0, "in_gyeongju"], "true", "result.entities[0].in_gyeongju"],
    ["곳(빠짐)", ["entities", 0, "place"], MISSING, "result.entities[0].place"],
    ["문장 목록(배열)", ["sentences"], [], "result.sentences"],
    ["문장 목록(글 하나)", ["sentences"], { a: "글" }, "result.sentences[]"],
    ["문장(숫자)", ["sentences"], { a: [3] }, "result.sentences[][0]"],
    ["나온 곳", ["mentions", 0, "via"], ["title"], "result.mentions[0].via[0]"],
    ["나온 곳(빈 목록)", ["mentions", 0, "via"], [], "result.mentions[0].via"],
    ["문장 번호", ["mentions", 0, "occurrences", 0, "sentence"], "0", "result.mentions[0].occurrences[0].sentence"],
    ["시작 위치", ["mentions", 0, "occurrences", 0, "start"], -1, "result.mentions[0].occurrences[0].start"],
    ["끝 위치", ["mentions", 0, "occurrences", 0, "end"], 2.5, "result.mentions[0].occurrences[0].end"],
    ["재위 연도", ["mentions", 0, "occurrences", 0, "regnal_year"], "3", "result.mentions[0].occurrences[0].regnal_year"],
    ["서기", ["mentions", 0, "occurrences", 0, "year"], "102", "result.mentions[0].occurrences[0].year"],
    ["연표 확인", ["mentions", 0, "occurrences", 0, "ok"], "false", "result.mentions[0].occurrences[0].ok"],
    ["관계 종류", ["relations", 0, "kind"], "touch", "result.relations[0].kind"],
    ["겹친 넓이 없음", ["relations", 0, "value"], null, "result.relations[0].value"],
    ["안에 있음에 값", ["relations", 1, "value"], 1, "result.relations[1].value"],
    ["거리 없음", ["relations", 2, "value"], null, "result.relations[2].value"],
    ["유산 수", ["summary", "heritage_count"], -1, "result.summary.heritage_count"],
    ["가를 수 없는 이름의 수", ["summary", "ambiguous_names", 0, "count"], "1", "result.summary.ambiguous_names[0].count"],
    ["주의 문장", ["notes"], "글", "result.notes"],
  ];

  function change(target: unknown, keys: readonly Key[], value: unknown): void {
    const parent = keys
      .slice(0, -1)
      .reduce((node, key) => node[key] as Record<Key, unknown>, target as Record<Key, unknown>);
    const last = keys[keys.length - 1]!;
    if (value === MISSING) delete parent[last];
    else parent[last] = value;
  }

  it.each(changes)("%s의 형식이 다르면 그 항목을 알리는 형식 오류다", async (_name, keys, value, path) => {
    const result = structuredClone(makeGraphResult());
    change(result, keys, value);
    answer({ available: true, result });
    expect(await failure(getGraph())).toMatchObject({ kind: "format", path });
  });
});
