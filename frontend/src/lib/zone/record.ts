/** 화면이 갖는 구역 하나 */
import type { PolygonGeometry } from "@/lib/api";
import type { ConditionForm } from "./conditions";
import { zoneMessages } from "./messages";

export const MAX_ZONES = 10;
export const NAME_LIMIT = 50;

export interface ZoneRecord {
  id: string;
  name: string;
  geometry: PolygonGeometry;
  form: ConditionForm;
}

/** 서버처럼 글자 수(UTF-16 단위가 아니라 코드 포인트)로 센다. */
export function isValidName(name: string): boolean {
  return name.trim() !== "" && [...name].length <= NAME_LIMIT;
}

/**
 * "구역 1"(영어 화면은 "Zone 1")부터. 두 언어의 "구역 N", "Zone N" 가운데 가장 큰 수의 다음이다
 * (지운 이름을 곧바로 다시 쓰지 않는다). 이름은 만들 때의 언어로 정해지고 뒤에 바뀌지 않는다.
 */
export function nextZoneName(zones: readonly { name: string }[]): string {
  const numbers = zones.map((zone) => Number(/^(?:구역|Zone) (\d+)$/.exec(zone.name)?.[1] ?? 0));
  return zoneMessages.list.defaultName(Math.max(0, ...numbers) + 1);
}

export function newZoneId(): string {
  return `z-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}
