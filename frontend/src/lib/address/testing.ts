/** 주소 시험에서 함께 쓰는 값. 시험 파일에서만 가져다 쓴다. 도로·동 이름은 지어낸 것이고 좌표는 임의의 값이다. */
import type { AddressMatch, AddressPlace, AddressSearchResponse, PlaceBasis, PlaceSource } from "@/lib/api/addresses";

export const POINT = { lon: 129.2, lat: 35.8 };

const SOURCES: Readonly<Record<PlaceBasis, PlaceSource>> = {
  entrance: "official",
  shops: "building",
  same_number: "estimate",
  road_shape: "estimate",
  neighbours: "estimate",
  lots: "estimate",
  town: "area",
  district: "area",
  withheld: "area",
};

const AREA_NAMES: Partial<Record<PlaceBasis, string>> = { town: "가상동", district: "가상읍", withheld: "가상동" };

function makeBounds(basis: PlaceBasis): AddressPlace["bounds"] {
  return SOURCES[basis] === "area"
    ? [129.19, 35.79, 129.21, 35.81]
    : [129.19834, 35.79865, 129.20166, 35.80135];
}

export function makePlace(basis: PlaceBasis = "shops", overrides: Partial<AddressPlace> = {}): AddressPlace {
  const source = SOURCES[basis];
  const isArea = source === "area";
  return {
    source,
    basis,
    lon: isArea ? null : POINT.lon,
    lat: isArea ? null : POINT.lat,
    within_m: source === "building" ? 100 : source === "estimate" ? 150 : null,
    bounds: makeBounds(basis),
    area_name: AREA_NAMES[basis] ?? null,
    ...overrides,
  };
}

export function makeMatch(basis: PlaceBasis = "shops", overrides: Partial<AddressMatch> = {}): AddressMatch {
  return {
    id: "990000000001-14-2",
    road_address: "시험로 14-2",
    lot_address: "가상동 12-3",
    matched_lot: null,
    building_name: "시험빌딩",
    postal_code: "00000",
    place: makePlace(basis),
    ...overrides,
  };
}

/** 여러 건 가운데 고르는 답에 쓸, 번호가 다른 주소들 */
export function makeMatches(count: number, basis: PlaceBasis = "shops"): AddressMatch[] {
  return Array.from({ length: count }, (_, index) =>
    makeMatch(basis, { id: `990000000001-${index + 1}`, road_address: `시험로 ${index + 1}`, building_name: null }),
  );
}

export function makeResponse(overrides: Partial<AddressSearchResponse> = {}): AddressSearchResponse {
  return {
    available: true,
    outcome: "found",
    query: { kind: "road", name: "시험로", number: "14-2" },
    total: 1,
    matches: [makeMatch()],
    roads: [],
    ...overrides,
  };
}

/** 영어 화면에서 `lang="ko"` 밖에 남은 한글. 글자와 읽어 주는 속성을 모두 본다. */
export function strayHangul(root: Element): string[] {
  const hangul = /[가-힣]/;
  const found: string[] = [];
  const outside = (element: Element | null): boolean => !element?.closest('[lang="ko"]');
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.textContent ?? "";
    if (hangul.test(text) && outside(node.parentElement)) found.push(text);
  }
  for (const element of [root, ...root.querySelectorAll("*")]) {
    for (const name of ["placeholder", "aria-label", "title"]) {
      const value = element.getAttribute(name) ?? "";
      if (hangul.test(value) && outside(element)) found.push(value);
    }
  }
  return found;
}
