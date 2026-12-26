/** 자리를 아는 정도를 나타내는 말. 부를 때의 언어로 만든다. */
import type { AddressPlace } from "@/lib/api/addresses";
import { addressMessages } from "./messages";

/** 결과 목록 오른쪽의 짧은 말 */
export function qualityLabel(place: AddressPlace): string {
  const text = addressMessages.quality;
  return place.source === "estimate" ? text.estimate(place.within_m ?? 0) : text[place.source];
}

/** 카드에 보일 근거 문장 */
export function basisSentence(place: AddressPlace): string {
  const text = addressMessages.card;
  switch (place.basis) {
    case "shops":
      return text.shops(place.within_m ?? 0);
    case "town":
    case "district":
      return text.unknownPosition(place.area_name ?? "");
    case "withheld":
      return text.withheld(place.area_name ?? "");
    default:
      return text[place.basis];
  }
}
