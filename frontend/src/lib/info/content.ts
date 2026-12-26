/** "정보" 패널이 쓰는 값을 만드는 순수 함수 */
import type { AddressPlaceShare, AddressSummary, HiddenBand, IndependentGroup } from "@/lib/api/address-summary";
import type { SourceInfo } from "@/lib/api";

/** 지정·보호구역과 하천·경계를 만든 자료(`data/catalog/datasets.json`의 번호) */
const ZONE_DATASET = "khs_designated_boundary";
const BASE_DATASET = "osm_gyeongju";

/** 시험에 든 수가 이보다 적으면 판단하기 어렵다고 알린다. */
export const FEW_SAMPLES = 30;

export { withTopicParticle } from "@/lib/i18n/particles";

/** 분석에 쓴 자료(`meta.sources`)에서 지정·보호구역과 하천·경계의 자료를 찾는다. 없으면 `undefined` */
export function referenceSources(sources: readonly SourceInfo[]): {
  zones: SourceInfo | undefined;
  base: SourceInfo | undefined;
} {
  const find = (id: string) => sources.find((source) => source.dataset_id === id);
  return { zones: find(ZONE_DATASET), base: find(BASE_DATASET) };
}

/** 수가 0인 근거는 뺀다. */
export function shownPlaces(summary: AddressSummary): readonly AddressPlaceShare[] {
  return summary.places.filter((place) => place.count > 0);
}

/** 거리 하나의 두 시험. 그 거리의 시험이 없으면 `null` */
export interface TestRow {
  distance: number;
  hidden: HiddenBand | null;
  independent: IndependentGroup | null;
}

export function testRows({ checks }: AddressSummary): readonly TestRow[] {
  const { bands } = checks.hidden;
  const { groups } = checks.independent;
  const distances = new Set([...bands, ...groups].map((item) => item.within_m));
  return [...distances]
    .sort((a, b) => a - b)
    .map((distance) => ({
      distance,
      hidden: bands.find((band) => band.within_m === distance) ?? null,
      independent: groups.find((group) => group.within_m === distance) ?? null,
    }));
}
