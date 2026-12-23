import { describe, expect, it, vi } from "vitest";
import { emptyConditionForm } from "@/lib/zone/conditions";
import { type ZoneRecord } from "@/lib/zone/record";
import { STORAGE_KEY, browserStorage, loadZones, saveZones, type ZoneStorage } from "@/lib/zone/storage";

const SQUARE = [
  [129.2, 35.8],
  [129.201, 35.8],
  [129.201, 35.801],
  [129.2, 35.801],
  [129.2, 35.8],
] as [number, number][];

function record(number: number): ZoneRecord {
  return {
    id: `zone-${number}`,
    name: `구역 ${number}`,
    geometry: { type: "Polygon", coordinates: [SQUARE] },
    form: { ...emptyConditionForm(), developmentType: "housing", buildingArea: "12,000" },
  };
}

function memory(initial?: string): ZoneStorage & { value: () => string | null } {
  let stored: string | null = initial ?? null;
  return {
    getItem: () => stored,
    setItem: (_, value) => {
      stored = value;
    },
    value: () => stored,
  };
}

const document = (...zones: unknown[]) => memory(JSON.stringify({ version: 1, zones }));

describe("구역 저장과 복원", () => {
  it("저장한 것을 그대로 읽는다(도형, 이름, 조건, 주변 거리)", () => {
    const storage = memory();

    expect(saveZones(storage, [record(1), record(2)])).toBe(true);

    expect(loadZones(storage)).toEqual({ zones: [record(1), record(2)], lost: false, available: true });
  });

  it("정해진 항목만 저장한다(분석 결과는 남기지 않는다)", () => {
    const storage = memory();

    saveZones(storage, [{ ...record(1), result: { secret: 1 } } as ZoneRecord]);

    const written = JSON.parse(storage.value() ?? "") as { zones: object[] };
    expect(Object.keys(written.zones[0] ?? {})).toEqual(["id", "name", "geometry", "form"]);
  });

  it("저장한 것이 없으면 비어 있고 버린 것도 없다", () => {
    expect(loadZones(memory())).toEqual({ zones: [], lost: false, available: true });
  });

  it.each(["{", "null", "[]", '{"version":2,"zones":[]}', '{"version":1}', '{"version":1,"zones":{}}'])(
    "읽을 수 없는 문서(%s)는 버리고 그 사실을 알린다",
    (raw) => {
      expect(loadZones(memory(raw))).toEqual({ zones: [], lost: true, available: true });
    },
  );

  const broken: [string, unknown][] = [
    ["객체가 아님", "zone"],
    ["id 없음", { ...record(3), id: undefined }],
    ["빈 id", { ...record(3), id: "" }],
    ["빈 이름", { ...record(3), name: "  " }],
    ["51자 이름", { ...record(3), name: "가".repeat(51) }],
    ["도형 없음", { ...record(3), geometry: null }],
    ["다른 도형", { ...record(3), geometry: { type: "Point", coordinates: [129.2, 35.8] } }],
    ["점이 모자란 고리", { ...record(3), geometry: { type: "Polygon", coordinates: [SQUARE.slice(0, 3)] } }],
    ["닫히지 않은 고리", { ...record(3), geometry: { type: "Polygon", coordinates: [SQUARE.slice(0, 4)] } }],
    ["숫자가 아닌 좌표", { ...record(3), geometry: { type: "Polygon", coordinates: [[["a", 35.8], ...SQUARE.slice(1, 4), ["a", 35.8]]] } }],
    ["범위 밖 좌표", { ...record(3), geometry: { type: "Polygon", coordinates: [[[229, 35.8], ...SQUARE.slice(1, 4), [229, 35.8]]] } }],
    ["고리가 없음", { ...record(3), geometry: { type: "Polygon", coordinates: [] } }],
  ];

  it.each(broken)("깨진 항목(%s)만 버리고 나머지는 살린다", (_, item) => {
    const loaded = loadZones(document(record(1), item, record(2)));

    expect(loaded.zones.map((zone) => zone.id)).toEqual(["zone-1", "zone-2"]);
    expect(loaded.lost).toBe(true);
  });

  it("꼭짓점이 2,000개를 넘는 도형은 버린다", () => {
    const ring = Array.from({ length: 2002 }, (_, index) => [129.2 + index * 1e-6, 35.8]);
    ring[ring.length - 1] = ring[0]!;

    const loaded = loadZones(document({ ...record(1), geometry: { type: "Polygon", coordinates: [ring] } }));

    expect(loaded).toEqual({ zones: [], lost: true, available: true });
  });

  it("좌표에 더 붙은 값과 항목은 버리고 [경도, 위도]만 남긴다", () => {
    const geometry = { type: "Polygon", bbox: [0], coordinates: [SQUARE.map(([x, y]) => [x, y, 10])] };

    const loaded = loadZones(document({ ...record(1), geometry }));

    expect(loaded.zones[0]?.geometry).toEqual({ type: "Polygon", coordinates: [SQUARE] });
  });

  it("같은 id는 처음 것만 남긴다", () => {
    const loaded = loadZones(document(record(1), { ...record(2), id: "zone-1" }));

    expect(loaded.zones.map((zone) => zone.name)).toEqual(["구역 1"]);
    expect(loaded.lost).toBe(true);
  });

  it("10개를 넘으면 앞의 10개만 남긴다", () => {
    const loaded = loadZones(document(...Array.from({ length: 12 }, (_, index) => record(index + 1))));

    expect(loaded.zones).toHaveLength(10);
    expect(loaded.zones.at(-1)?.name).toBe("구역 10");
    expect(loaded.lost).toBe(true);
  });

  it("50자 이름(글자 수는 서버처럼 코드 단위가 아니라 글자로 센다)은 남긴다", () => {
    const name = "😀".repeat(50);

    const loaded = loadZones(document({ ...record(1), name }));

    expect(loaded.zones[0]?.name).toBe(name);
    expect(loaded.lost).toBe(false);
  });

  it.each([
    ["없는 개발 유형", { developmentType: "castle" }, { developmentType: "" }],
    ["글자가 아닌 값", { buildingArea: 12 }, { buildingArea: "" }],
    ["너무 긴 값", { floorsAbove: "1".repeat(41) }, { floorsAbove: "" }],
    ["빠진 주변 거리", { buffer: undefined }, { buffer: "500" }],
  ])("조건 가운데 %s만 비우고 구역은 살린다", (_, damage, expected) => {
    const loaded = loadZones(document({ ...record(1), form: { ...record(1).form, ...damage } }));

    expect(loaded.zones).toHaveLength(1);
    expect(loaded.zones[0]?.form).toEqual({ ...record(1).form, ...expected });
    expect(loaded.lost).toBe(true);
  });

  it("조건 묶음이 통째로 없으면 처음 값으로 둔다", () => {
    const loaded = loadZones(document({ ...record(1), form: undefined }));

    expect(loaded.zones[0]?.form).toEqual(emptyConditionForm());
    expect(loaded.lost).toBe(true);
  });
});

describe("저장할 수 없는 환경", () => {
  const blocked: ZoneStorage = {
    getItem: () => {
      throw new DOMException("막힘", "SecurityError");
    },
    setItem: () => {
      throw new DOMException("가득 참", "QuotaExceededError");
    },
  };

  it("읽지 못하면 쓸 수 없다고 알린다", () => {
    expect(loadZones(blocked)).toEqual({ zones: [], lost: false, available: false });
    expect(loadZones(null)).toEqual({ zones: [], lost: false, available: false });
  });

  it("저장하지 못하면 false를 준다", () => {
    expect(saveZones(blocked, [record(1)])).toBe(false);
    expect(saveZones(null, [record(1)])).toBe(false);
  });

  it("localStorage에 접근하는 것부터 막혀 있으면 null이다", () => {
    vi.spyOn(window, "localStorage", "get").mockImplementation(() => {
      throw new DOMException("막힘", "SecurityError");
    });

    expect(browserStorage()).toBeNull();
  });

  it("쓸 수 있으면 localStorage를 준다", () => {
    expect(browserStorage()).toBe(window.localStorage);
  });

  it("저장 이름은 한 곳에 있다", () => {
    const storage = memory();
    const setItem = vi.spyOn(storage, "setItem");

    saveZones(storage, []);

    expect(setItem).toHaveBeenCalledWith(STORAGE_KEY, '{"version":1,"zones":[]}');
  });
});
