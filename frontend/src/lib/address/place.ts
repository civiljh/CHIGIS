/** 고른 주소의 자리를 다루는 작은 규칙 */
import type { AddressPlace } from "@/lib/api/addresses";
import type { LonLat } from "@/lib/api";

/** 건물의 자리라고 할 만큼 좁혀져 있어 지도에 점을 찍고 그 격자를 고를 수 있는 곳. 아니면 null */
export function certainPoint(place: AddressPlace): LonLat | null {
  if (place.source !== "official" && place.source !== "building") return null;
  return place.lon === null || place.lat === null ? null : { lon: place.lon, lat: place.lat };
}
