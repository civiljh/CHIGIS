import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  BASEMAP_STYLE_TIMEOUT_MS,
  BLANK_STYLE,
  BasemapStyleError,
  createBlankStyle,
  DEFAULT_BASEMAP_STYLE_URL,
  FALLBACK_BACKGROUND,
  fetchStyleJson,
  isStyleJson,
  loadBasemapStyle,
  resolveBasemapStyleUrl,
  toKoreanLabels,
  type StyleJson,
} from "@/lib/map/basemap-style";

/** OpenFreeMap Positron의 실제 구조를 줄여 옮긴 시험용 스타일. 지명 레이어는 영문·한글 병기 표현식을 쓴다. */
const NAME_FIELD_PLACE = [
  "case",
  ["has", "name:nonlatin"],
  ["concat", ["get", "name:latin"], "\n", ["get", "name:nonlatin"]],
  ["coalesce", ["get", "name_en"], ["get", "name"]],
];
const NAME_FIELD_ROAD = [
  "case",
  ["has", "name:nonlatin"],
  ["concat", ["get", "name:latin"], " ", ["get", "name:nonlatin"]],
  ["coalesce", ["get", "name_en"], ["get", "name"]],
];
const SHIELD_FIELD = ["to-string", ["get", "ref"]];
const KOREAN_ONLY = ["coalesce", ["get", "name:ko"], ["get", "name"]];

function sampleStyle(): StyleJson {
  return {
    version: 8,
    sources: { openmaptiles: { type: "vector", url: "https://tiles.example.test/planet" } },
    glyphs: "https://tiles.example.test/fonts/{fontstack}/{range}.pbf",
    sprite: "https://tiles.example.test/sprites/ofm",
    layers: [
      { id: "background", type: "background", paint: { "background-color": "rgb(242,243,240)" } },
      {
        id: "road",
        type: "line",
        source: "openmaptiles",
        "source-layer": "transportation",
        paint: { "line-color": "#fff" },
      },
      {
        id: "label_city",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "place",
        layout: { "text-field": NAME_FIELD_PLACE, "text-font": ["Noto Sans Regular"], "text-size": 14 },
      },
      {
        id: "water_name_point_label",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "water_name",
        layout: { "text-field": NAME_FIELD_PLACE, "text-font": ["Noto Sans Italic"] },
      },
      {
        id: "highway-name-major",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "transportation_name",
        layout: { "text-field": NAME_FIELD_ROAD, "symbol-placement": "line" },
      },
      {
        id: "highway-shield-non-us",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "transportation_name",
        layout: { "text-field": SHIELD_FIELD, "icon-image": "shield" },
      },
      {
        id: "highway-shield-us-interstate",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "transportation_name",
        layout: { "text-field": SHIELD_FIELD },
      },
      {
        id: "road_shield_us",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "transportation_name",
        layout: { "text-field": SHIELD_FIELD },
      },
      {
        id: "road_oneway",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "transportation",
        layout: { "icon-image": "oneway" },
      },
    ],
  };
}

function layerById(style: StyleJson, id: string): Record<string, unknown> {
  const layer = style.layers.find((candidate) => candidate["id"] === id);
  if (!layer) throw new Error(`레이어 ${id}를 찾지 못했다`);
  return layer;
}

function textField(style: StyleJson, id: string): unknown {
  const layout = layerById(style, id)["layout"] as Record<string, unknown> | undefined;
  return layout?.["text-field"];
}

describe("toKoreanLabels", () => {
  it("지명을 쓰는 text-field만 한국어 우선 표현식으로 바꾼다", () => {
    const converted = toKoreanLabels(sampleStyle());

    expect(textField(converted, "label_city")).toEqual(KOREAN_ONLY);
    expect(textField(converted, "water_name_point_label")).toEqual(KOREAN_ONLY);
    expect(textField(converted, "highway-name-major")).toEqual(KOREAN_ONLY);
  });

  it("도로 번호 방패 레이어는 글자 하나도 바꾸지 않는다", () => {
    const original = sampleStyle();
    const converted = toKoreanLabels(original);

    for (const id of ["highway-shield-non-us", "highway-shield-us-interstate", "road_shield_us"]) {
      expect(JSON.stringify(layerById(converted, id))).toBe(JSON.stringify(layerById(original, id)));
    }
  });

  it("글자가 없는 레이어와 다른 속성은 그대로 둔다", () => {
    const original = sampleStyle();
    const converted = toKoreanLabels(original);

    expect(layerById(converted, "background")).toEqual(layerById(original, "background"));
    expect(layerById(converted, "road")).toEqual(layerById(original, "road"));
    expect(layerById(converted, "road_oneway")).toEqual(layerById(original, "road_oneway"));
    expect(converted.sources).toEqual(original.sources);
    expect(converted["glyphs"]).toBe(original["glyphs"]);
    expect(converted["sprite"]).toBe(original["sprite"]);
    expect(converted.layers.map((layer) => layer["id"])).toEqual(
      original.layers.map((layer) => layer["id"]),
    );
  });

  it("바뀐 레이어도 text-field 밖의 layout 속성은 유지한다", () => {
    const converted = toKoreanLabels(sampleStyle());
    const layout = layerById(converted, "label_city")["layout"] as Record<string, unknown>;

    expect(layout["text-font"]).toEqual(["Noto Sans Regular"]);
    expect(layout["text-size"]).toBe(14);
  });

  it("원본 객체를 바꾸지 않고 새 객체를 돌려준다", () => {
    const original = sampleStyle();
    const before = JSON.stringify(original);

    const converted = toKoreanLabels(original);

    expect(JSON.stringify(original)).toBe(before);
    expect(converted).not.toBe(original);
    expect(converted.layers).not.toBe(original.layers);
  });

  it("결과와 원본이 내부 객체를 공유하지 않는다", () => {
    const original = sampleStyle();
    const converted = toKoreanLabels(original);

    (layerById(converted, "background")["paint"] as Record<string, unknown>)["background-color"] = "#000";
    (converted.sources["openmaptiles"] as Record<string, unknown>)["url"] = "changed";

    expect(layerById(original, "background")["paint"]).toEqual({
      "background-color": "rgb(242,243,240)",
    });
    expect((original.sources["openmaptiles"] as Record<string, unknown>)["url"]).toBe(
      "https://tiles.example.test/planet",
    );
  });

  it("바뀐 레이어끼리 같은 배열을 공유하지 않는다", () => {
    const converted = toKoreanLabels(sampleStyle());

    expect(textField(converted, "label_city")).not.toBe(textField(converted, "highway-name-major"));
  });

  it("두 번 적용해도 결과가 같다", () => {
    const once = toKoreanLabels(sampleStyle());

    expect(toKoreanLabels(once)).toEqual(once);
  });

  it("예전 문자열 표기({name}, {name:latin})도 지명으로 보고 바꾼다", () => {
    const style: StyleJson = {
      version: 8,
      sources: {},
      layers: [
        { id: "a", type: "symbol", layout: { "text-field": "{name}" } },
        { id: "b", type: "symbol", layout: { "text-field": "{name:latin}\n{name:nonlatin}" } },
        { id: "c", type: "symbol", layout: { "text-field": "{name_en}" } },
        { id: "d", type: "symbol", layout: { "text-field": "{ref}" } },
      ],
    };

    const converted = toKoreanLabels(style);

    expect(textField(converted, "a")).toEqual(KOREAN_ONLY);
    expect(textField(converted, "b")).toEqual(KOREAN_ONLY);
    expect(textField(converted, "c")).toEqual(KOREAN_ONLY);
    expect(textField(converted, "d")).toBe("{ref}");
  });

  it("name 이름이 아닌 속성(housename, name 접두어 없음)은 지명으로 보지 않는다", () => {
    const style: StyleJson = {
      version: 8,
      sources: {},
      layers: [
        { id: "a", type: "symbol", layout: { "text-field": ["get", "housename"] } },
        { id: "b", type: "symbol", layout: { "text-field": ["get", "ele"] } },
        { id: "c", type: "symbol", layout: { "text-field": ["to-string", ["get", "rank"]] } },
      ],
    };

    const converted = toKoreanLabels(style);

    expect(converted).toEqual(style);
  });

  it("symbol이 아닌 레이어의 layout은 건드리지 않는다", () => {
    const style: StyleJson = {
      version: 8,
      sources: {},
      layers: [{ id: "x", type: "line", layout: { "text-field": ["get", "name"] } }],
    };

    expect(toKoreanLabels(style)).toEqual(style);
  });

  it("layout이 없거나 text-field가 없는 symbol 레이어에서도 오류가 없다", () => {
    const style: StyleJson = {
      version: 8,
      sources: {},
      layers: [
        { id: "x", type: "symbol" },
        { id: "y", type: "symbol", layout: {} },
      ],
    };

    expect(toKoreanLabels(style)).toEqual(style);
  });
});

describe("isStyleJson", () => {
  it("version 8, sources 객체, layers 배열이 있으면 스타일로 본다", () => {
    expect(isStyleJson({ version: 8, sources: {}, layers: [] })).toBe(true);
    expect(isStyleJson(sampleStyle())).toBe(true);
  });

  it.each([
    ["null", null],
    ["빈 객체", {}],
    ["배열", []],
    ["문자열", "style"],
    ["숫자", 8],
    ["version 7", { version: 7, sources: {}, layers: [] }],
    ["version 누락", { sources: {}, layers: [] }],
    ["sources 누락", { version: 8, layers: [] }],
    ["sources가 배열", { version: 8, sources: [], layers: [] }],
    ["layers 누락", { version: 8, sources: {} }],
    ["layers가 객체", { version: 8, sources: {}, layers: {} }],
    ["id 없는 레이어", { version: 8, sources: {}, layers: [{ type: "background" }] }],
    ["type 없는 레이어", { version: 8, sources: {}, layers: [{ id: "a" }] }],
    ["객체가 아닌 레이어", { version: 8, sources: {}, layers: ["background"] }],
  ])("%s는 스타일이 아니다", (_name, value) => {
    expect(isStyleJson(value)).toBe(false);
  });
});

describe("resolveBasemapStyleUrl", () => {
  it("값이 없거나 비어 있으면 기본 주소를 쓴다", () => {
    expect(resolveBasemapStyleUrl(undefined)).toBe(DEFAULT_BASEMAP_STYLE_URL);
    expect(resolveBasemapStyleUrl("")).toBe(DEFAULT_BASEMAP_STYLE_URL);
    expect(resolveBasemapStyleUrl("   ")).toBe(DEFAULT_BASEMAP_STYLE_URL);
  });

  it("값이 있으면 앞뒤 공백을 지우고 그대로 쓴다", () => {
    expect(resolveBasemapStyleUrl("  https://maps.example.test/style.json ")).toBe(
      "https://maps.example.test/style.json",
    );
  });

  it("기본 주소는 OpenFreeMap Positron이다", () => {
    expect(DEFAULT_BASEMAP_STYLE_URL).toBe("https://tiles.openfreemap.org/styles/positron");
  });
});

describe("대체 배경 스타일", () => {
  it("단색 #e9eef0 배경 레이어 하나로 이루어진다", () => {
    expect(FALLBACK_BACKGROUND).toBe("#e9eef0");
    expect(isStyleJson(BLANK_STYLE)).toBe(true);
    expect(BLANK_STYLE.layers).toHaveLength(1);
    expect(BLANK_STYLE.layers[0]).toMatchObject({
      type: "background",
      paint: { "background-color": "#e9eef0" },
    });
    expect(BLANK_STYLE.sources).toEqual({});
  });

  it("createBlankStyle은 호출할 때마다 독립된 복사본을 돌려준다", () => {
    const first = createBlankStyle();
    const second = createBlankStyle();

    first.layers.push({ id: "extra", type: "background" });

    expect(second.layers).toHaveLength(1);
    expect(BLANK_STYLE.layers).toHaveLength(1);
  });
});

function jsonResponse(body: unknown, init?: ResponseInit): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
    ...init,
  });
}

/** 취소 신호를 따르면서 끝내 응답하지 않는 fetch. */
function hangingFetch(): typeof fetch {
  return ((_input: RequestInfo | URL, init?: RequestInit) =>
    new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () => {
        reject(new DOMException("The operation was aborted.", "AbortError"));
      });
    })) as typeof fetch;
}

describe("fetchStyleJson", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("성공하면 검증된 스타일을 돌려주고, 쿠키 없이 JSON을 요청한다", async () => {
    const fetchFn = vi.fn(async () => jsonResponse(sampleStyle()));

    const style = await fetchStyleJson("https://styles.example.test/a", { fetchFn });

    expect(isStyleJson(style)).toBe(true);
    expect(fetchFn).toHaveBeenCalledTimes(1);
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://styles.example.test/a");
    expect(init.credentials).toBe("omit");
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });

  it("HTTP 오류는 http 종류의 오류와 상태 코드를 돌려준다", async () => {
    const fetchFn = vi.fn(async () => new Response("서버 오류", { status: 503 }));

    const error = await fetchStyleJson("https://styles.example.test/a", { fetchFn }).catch(
      (e: unknown) => e,
    );

    expect(error).toBeInstanceOf(BasemapStyleError);
    expect(error).toMatchObject({ kind: "http", status: 503 });
  });

  it("404도 http 오류다", async () => {
    const fetchFn = vi.fn(async () => new Response("", { status: 404 }));

    await expect(fetchStyleJson("https://styles.example.test/a", { fetchFn })).rejects.toMatchObject({
      kind: "http",
      status: 404,
    });
  });

  it("JSON이 아닌 본문은 invalid 오류다", async () => {
    const fetchFn = vi.fn(async () => new Response("<html>not json</html>", { status: 200 }));

    await expect(fetchStyleJson("https://styles.example.test/a", { fetchFn })).rejects.toMatchObject({
      kind: "invalid",
    });
  });

  it.each([
    ["빈 객체", {}],
    ["배열", []],
    ["지원하지 않는 버전", { version: 7, sources: {}, layers: [] }],
    ["layers 누락", { version: 8, sources: {} }],
  ])("JSON이지만 스타일이 아닌 본문(%s)은 invalid 오류다", async (_name, body) => {
    const fetchFn = vi.fn(async () => jsonResponse(body));

    await expect(fetchStyleJson("https://styles.example.test/a", { fetchFn })).rejects.toMatchObject({
      kind: "invalid",
    });
  });

  it("연결 자체가 실패하면 network 오류다", async () => {
    const fetchFn = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });

    await expect(fetchStyleJson("https://styles.example.test/a", { fetchFn })).rejects.toMatchObject({
      kind: "network",
    });
  });

  it("기본 제한 시간은 8초다", () => {
    expect(BASEMAP_STYLE_TIMEOUT_MS).toBe(8000);
  });

  it("8초 안에 응답이 없으면 timeout 오류다", async () => {
    vi.useFakeTimers();
    const promise = fetchStyleJson("https://styles.example.test/a", { fetchFn: hangingFetch() });
    const outcome = promise.then(
      () => "resolved",
      (e: unknown) => e,
    );

    await vi.advanceTimersByTimeAsync(BASEMAP_STYLE_TIMEOUT_MS - 1);
    // 아직 끝나지 않았어야 한다
    const early = await Promise.race([outcome, Promise.resolve("pending")]);
    expect(early).toBe("pending");

    await vi.advanceTimersByTimeAsync(1);
    expect(await outcome).toMatchObject({ kind: "timeout" });
  });

  it("헤더는 왔지만 본문이 오지 않아도 제한 시간 안에 끝낸다", async () => {
    vi.useFakeTimers();
    const fetchFn = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          init?.signal?.addEventListener("abort", () => {
            controller.error(new DOMException("The operation was aborted.", "AbortError"));
          });
        },
      });
      return new Response(body, { status: 200 });
    });
    const outcome = fetchStyleJson("https://styles.example.test/a", { fetchFn }).then(
      () => "resolved",
      (e: unknown) => e,
    );

    await vi.advanceTimersByTimeAsync(BASEMAP_STYLE_TIMEOUT_MS);

    expect(await outcome).toMatchObject({ kind: "timeout" });
  });

  it("제한 시간을 바꿀 수 있다", async () => {
    vi.useFakeTimers();
    const outcome = fetchStyleJson("https://styles.example.test/a", {
      fetchFn: hangingFetch(),
      timeoutMs: 50,
    }).then(
      () => "resolved",
      (e: unknown) => e,
    );

    await vi.advanceTimersByTimeAsync(50);

    expect(await outcome).toMatchObject({ kind: "timeout" });
  });

  it("끝나면 타이머를 남기지 않는다", async () => {
    vi.useFakeTimers();
    const fetchFn = vi.fn(async () => jsonResponse(sampleStyle()));

    await fetchStyleJson("https://styles.example.test/a", { fetchFn });

    expect(vi.getTimerCount()).toBe(0);
  });

  it("실패해도 타이머를 남기지 않는다", async () => {
    vi.useFakeTimers();
    const fetchFn = vi.fn(async () => new Response("", { status: 500 }));

    await fetchStyleJson("https://styles.example.test/a", { fetchFn }).catch(() => undefined);

    expect(vi.getTimerCount()).toBe(0);
  });

  it("호출한 쪽이 취소하면 BasemapStyleError가 아니라 AbortError를 던진다", async () => {
    const controller = new AbortController();
    const promise = fetchStyleJson("https://styles.example.test/a", {
      fetchFn: hangingFetch(),
      signal: controller.signal,
    });
    const outcome = promise.then(
      () => "resolved",
      (e: unknown) => e,
    );

    controller.abort();
    const error = await outcome;

    expect(error).not.toBeInstanceOf(BasemapStyleError);
    expect(error).toMatchObject({ name: "AbortError" });
  });

  it("이미 취소된 신호로는 요청을 보내지 않는다", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetchFn = vi.fn(async () => jsonResponse(sampleStyle()));

    await expect(
      fetchStyleJson("https://styles.example.test/a", { fetchFn, signal: controller.signal }),
    ).rejects.toMatchObject({ name: "AbortError" });
    expect(fetchFn).not.toHaveBeenCalled();
  });

  describe("취소 뒤 타이머", () => {
    beforeEach(() => {
      vi.useFakeTimers();
    });

    it("취소하면 제한 시간 타이머도 정리한다", async () => {
      const controller = new AbortController();
      const outcome = fetchStyleJson("https://styles.example.test/a", {
        fetchFn: hangingFetch(),
        signal: controller.signal,
      }).catch(() => "aborted");

      controller.abort();
      await outcome;

      expect(vi.getTimerCount()).toBe(0);
    });
  });
});

describe("loadBasemapStyle", () => {
  it("받은 스타일에 한국어 지명 변환까지 적용해 돌려준다", async () => {
    const fetchFn = vi.fn(async () => jsonResponse(sampleStyle()));

    const style = await loadBasemapStyle("https://styles.example.test/a", { fetchFn });

    expect(textField(style, "label_city")).toEqual(KOREAN_ONLY);
    expect(textField(style, "road_shield_us")).toEqual(SHIELD_FIELD);
  });

  it("실패는 그대로 전달한다", async () => {
    const fetchFn = vi.fn(async () => new Response("", { status: 500 }));

    await expect(loadBasemapStyle("https://styles.example.test/a", { fetchFn })).rejects.toBeInstanceOf(
      BasemapStyleError,
    );
  });
});
