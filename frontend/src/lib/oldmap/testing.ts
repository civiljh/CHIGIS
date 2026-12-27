/**
 * 시험용 옛 지도 읽기 결과와 벡터 타일(단위 시험과 E2E). 수, 주소, 지문은 모두 지어낸 값이며 실제 지도나
 * 실제 결과와 상관이 없다.
 */
import { zxyToTileId } from "pmtiles";
import type { OldmapResult, Share } from "@/lib/api/oldmap";
import type { Language } from "@/lib/i18n/language";

const name = (language: Language, ko: string, en: string): string => (language === "en" ? en : ko);

const BOUNDS = [128.9, 35.6, 129.6, 36.1] as const;

export function makeOldmapResult(language: Language = "ko"): OldmapResult {
  const t = (ko: string, en: string): string => name(language, ko, en);
  const share = (value: number, low: number, high: number): Share => [value, low, high];
  const tiles = (layer: string, mark: string, min_zoom: number) => ({
    sha256: mark.repeat(64),
    size_bytes: 1000,
    count: 10,
    min_zoom,
    max_zoom: 14,
    layer,
    bounds: BOUNDS,
  });
  const to = (counts: readonly number[], shares: readonly Share[] | null) =>
    (["forest", "cropland", "built", "water", "other"] as const).map((cover, at) => ({
      cover,
      cells: counts[at]!,
      share: shares?.[at] ?? null,
    }));

  return {
    schema_version: 1,
    created_at: "2030-01-01T00:00:00Z",
    title: t("옛 지도에서 읽은 땅 쓰임", "Land use read from the old map"),
    cell_m: 100,
    levels: [0.5, 0.7],
    classes: [
      { id: "paddy", name: t("논", "Rice paddy"), legend: t("畓 (시험용 논)", "畓 (test paddy)"), cells: 11111, few_tests: false },
      { id: "dry", name: t("밭·뜰", "Dry field and yard"), legend: t("시험용 빈칸", "Test blank"), cells: 2222, few_tests: true },
      { id: "village", name: t("마을", "Village"), legend: t("시험용 집", "Test houses"), cells: 3333, few_tests: true },
      { id: "forest", name: t("숲", "Forest"), legend: t("시험용 숲", "Test forest"), cells: 4444, few_tests: false },
      { id: "waste", name: t("황무지", "Wasteland"), legend: t("荒地 (시험용)", "荒地 (test)"), cells: 5555, few_tests: false },
      { id: "sand", name: t("모래·물가", "Sand and waterside"), legend: t("시험용 모래", "Test sand"), cells: 666, few_tests: true },
    ],
    symbols: (
      [
        ["paddy", "논", "Rice paddy", true, 100],
        ["waste", "황무지", "Wasteland", true, 200],
        ["pine", "작은 소나무", "Small pine", true, 300],
        ["conifer", "침엽수", "Conifer", true, 400],
        ["broadleaf", "활엽수", "Broadleaf tree", false, 12],
        ["trig", "삼각점", "Triangulation point", false, 4],
      ] as const
    ).map(([id, ko, en, shown, total]) => ({
      id,
      name: t(ko, en),
      count: total,
      shown,
      labels: shown ? 60 : 8,
      found: 50,
      matched: 45,
      precision: shown ? share(90, 82.1, 95.5) : null,
      recall: shown ? share(75, 66.4, 83.2) : null,
    })),
    test: {
      sure: { cells: 80, matched: 72, share: share(90, 84, 94.1), kappa: 0.8 },
      known: { cells: 96, matched: 81, share: share(84.4, 77.2, 89.6), kappa: 0.7 },
      terrain_only: share(50, 42.3, 57.7),
      most_common: share(40, 32.7, 48),
      unread: 4,
      matrix: [
        [21, 0, 1, 0, 0, 0],
        [0, 2, 0, 1, 0, 0],
        [1, 0, 7, 0, 0, 0],
        [0, 0, 0, 25, 3, 0],
        [0, 0, 0, 2, 26, 0],
        [0, 1, 0, 0, 0, 0],
      ],
      levels: [
        { level: 1, name: t("낮음", "Low"), cells: 20, matched: 13 },
        { level: 2, name: t("보통", "Moderate"), cells: 30, matched: 26 },
        { level: 3, name: t("높음", "High"), cells: 46, matched: 42 },
      ],
    },
    sample: {
      cells: 260,
      read: 231,
      ambiguous: 57,
      old: [
        { class: "paddy", cells: 40, share: share(17.3, 13.3, 22.2) },
        { class: "dry", cells: 9, share: share(3.9, 2.3, 6.4) },
        { class: "village", cells: 12, share: share(5.2, 3.3, 8) },
        { class: "forest", cells: 70, share: share(30.3, 25.6, 35.5) },
        // 98/231 = 42.42…%: 소수 한 자리(42.4)를 다시 반올림하지 않고 칸 수에서 구하는지 본다.
        { class: "waste", cells: 98, share: share(42.4, 37.2, 47.8) },
        { class: "sand", cells: 2, share: share(0.9, 0.3, 2.6) },
      ],
      now: [
        {
          class: "paddy",
          cells: 40,
          to: to([6, 28, 4, 0, 2], [share(15, 8.2, 25.8), share(70, 57.1, 80.4), share(10, 4.7, 19.9), share(0, 0, 6.3), share(5, 1.8, 13.1)]),
        },
        { class: "dry", cells: 9, to: to([2, 3, 4, 0, 0], null) },
        { class: "village", cells: 12, to: to([3, 4, 5, 0, 0], null) },
        {
          class: "forest",
          cells: 70,
          to: to([66, 1, 1, 0, 2], [share(94.3, 87.9, 97.4), share(1.4, 0.4, 6), share(1.4, 0.4, 6), share(0, 0, 3.7), share(2.9, 1, 8.1)]),
        },
        {
          class: "waste",
          cells: 98,
          to: to([90, 2, 3, 0, 3], [share(91.8, 86, 95.4), share(2, 0.7, 6), share(3.1, 1.3, 7.4), share(0, 0, 2.7), share(3.1, 1.3, 7.4)]),
        },
        { class: "sand", cells: 2, to: to([1, 0, 0, 1, 0], null) },
      ],
    },
    covers: [
      { id: "forest", name: t("숲", "Forest") },
      { id: "cropland", name: t("농경지", "Farmland") },
      { id: "built", name: t("시가지", "Built-up area") },
      { id: "water", name: t("물", "Water") },
      { id: "other", name: t("그 밖", "Other") },
    ],
    changes: [
      { id: 0, name: t("그대로", "Unchanged"), cells: 700 },
      { id: 1, name: t("숲이 됨", "Became forest"), cells: 800 },
      { id: 2, name: t("시가지가 됨", "Became built-up area"), cells: 90 },
      { id: 3, name: t("농경지가 됨", "Became farmland"), cells: 50 },
      { id: 4, name: t("그 밖으로 바뀜", "Changed to other"), cells: 60 },
    ],
    land_tiles: tiles("land", "a", 9),
    symbol_tiles: tiles("symbols", "b", 12),
    labels: { reader: "ai", expert_review: false, train_cells: 300, test_cells: 100, test_windows: 24, random_cells: 260 },
    model: { name: "test-model-1", parameters: 12345, weights_sha256: "c".repeat(64), classifier_sha256: "d".repeat(64) },
    notes: [
      t("시험용 안내: 라벨은 AI가 읽었습니다.", "Test note: AI read the labels."),
      t("시험용 안내: 유산 기호는 찾지 않았습니다.", "Test note: heritage symbols were not searched for."),
    ],
    attribution: [t("시험용 옛 지도 출처", "Test old map source"), "© test cover data"],
    license: t("시험용 이용 조건", "Test terms"),
  };
}

// ---- 벡터 타일(MVT)과 PMTiles 묶음 -----------------------------------------------

const EXTENT = 4096;

function varint(value: number): number[] {
  const bytes: number[] = [];
  let rest = value;
  do {
    const low = rest % 128;
    rest = Math.floor(rest / 128);
    bytes.push(rest > 0 ? low + 128 : low);
  } while (rest > 0);
  return bytes;
}

const zigzag = (value: number): number => (value < 0 ? -value * 2 - 1 : value * 2);
const numberField = (field: number, value: number): number[] => [...varint(field * 8), ...varint(value)];
const bytesField = (field: number, bytes: readonly number[]): number[] => [
  ...varint(field * 8 + 2),
  ...varint(bytes.length),
  ...bytes,
];
const textBytes = (value: string): number[] => [...new TextEncoder().encode(value)];

export interface TileFeature {
  /** 0 이상의 정수 속성 */
  properties: Readonly<Record<string, number>>;
  geometry: "square" | "center";
}

/** 타일 전체를 덮는 네모 */
function geometryOf(kind: TileFeature["geometry"]): { type: 1 | 3; commands: number[] } {
  const half = zigzag(EXTENT / 2);
  if (kind === "center") return { type: 1, commands: [9, half, half] };
  const side = EXTENT;
  const commands = [9, 0, 0, 26, zigzag(side), 0, 0, zigzag(side), zigzag(-side), 0, 15];
  return { type: 3, commands };
}

/** 레이어 하나짜리 MVT */
export function encodeTile(layer: string, features: readonly TileFeature[]): number[] {
  const keys: string[] = [];
  const values: number[] = [];
  const indexOf = <T>(list: T[], item: T): number => {
    if (!list.includes(item)) list.push(item);
    return list.indexOf(item);
  };
  const encoded = features.flatMap((feature) => {
    const tags = Object.entries(feature.properties).flatMap(([key, value]) => [
      indexOf(keys, key),
      indexOf(values, value),
    ]);
    const { type, commands } = geometryOf(feature.geometry);
    return bytesField(2, [
      ...bytesField(2, tags.flatMap(varint)),
      ...numberField(3, type),
      ...bytesField(4, commands.flatMap(varint)),
    ]);
  });
  return bytesField(3, [
    ...bytesField(1, textBytes(layer)),
    ...encoded,
    ...keys.flatMap((key) => bytesField(3, textBytes(key))),
    ...values.flatMap((value) => bytesField(4, numberField(4, value))),
    ...numberField(5, EXTENT),
    ...numberField(15, 2),
  ]);
}

const HEADER_BYTES = 127;

/** `minZoom`–`maxZoom`의 모든 타일이 같은 MVT 하나를 가리키는 PMTiles(압축 없음) */
export function fakeVectorArchive(tile: readonly number[], minZoom: number, maxZoom: number): Uint8Array {
  const start = zxyToTileId(minZoom, 0, 0);
  const length = zxyToTileId(maxZoom + 1, 0, 0) - start;
  // 목록: 항목 수, 타일 번호, 이어지는 수, 길이, 위치 + 1
  const directory = [1, ...varint(start), ...varint(length), ...varint(tile.length), 1];
  const metadata = textBytes("{}");
  const header = new Uint8Array(HEADER_BYTES);
  const view = new DataView(header.buffer);
  header.set(textBytes("PMTiles"), 0);
  view.setUint8(7, 3);
  const sections = [
    [HEADER_BYTES, directory.length],
    [HEADER_BYTES + directory.length, metadata.length],
    [HEADER_BYTES + directory.length + metadata.length, 0],
    [HEADER_BYTES + directory.length + metadata.length, tile.length],
  ] as const;
  sections.forEach(([offset, size], index) => {
    view.setBigUint64(8 + index * 16, BigInt(offset), true);
    view.setBigUint64(16 + index * 16, BigInt(size), true);
  });
  view.setBigUint64(72, BigInt(length), true);
  view.setBigUint64(80, 1n, true);
  view.setBigUint64(88, 1n, true);
  // 묶음 정렬 아님, 압축 없음(1), MVT(1)
  header.set([0, 1, 1, 1, minZoom, maxZoom], 96);
  const [west, south, east, north] = BOUNDS;
  [west, south, east, north].forEach((value, index) => view.setInt32(102 + index * 4, Math.round(value * 1e7), true));
  view.setUint8(118, 10);
  view.setInt32(119, Math.round(((west + east) / 2) * 1e7), true);
  view.setInt32(123, Math.round(((south + north) / 2) * 1e7), true);
  return Uint8Array.from([...header, ...directory, ...metadata, ...tile]);
}

/** 모든 곳이 같은 값의 칸인 땅 타일 묶음 */
export function fakeLandArchive(properties: Readonly<Record<string, number>>): Uint8Array {
  return fakeVectorArchive(encodeTile("land", [{ properties, geometry: "square" }]), 9, 14);
}

export function fakeSymbolArchive(kind: number): Uint8Array {
  return fakeVectorArchive(encodeTile("symbols", [{ properties: { k: kind }, geometry: "center" }]), 12, 14);
}
