"use client";

/**
 * 지도 위에서 고른 주소의 카드. 자리를 어떻게 알았는지와 얼마나 믿을 수 있는지를 적는다.
 * 어림한 자리에서는 격자를 고르지 않는다. 사용자가 지도에서 실제 건물을 누른다.
 */
import { useEffect, useRef, type RefObject } from "react";
import { Button } from "@/components/button";
import { addressMessages } from "@/lib/address/messages";
import { certainPoint } from "@/lib/address/place";
import { basisSentence } from "@/lib/address/sentences";
import type { LonLat } from "@/lib/api";
import type { AddressMatch } from "@/lib/api/addresses";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { selectCell } from "@/lib/selection";
import { useMapStore, type SelectionState } from "@/lib/store";

/** 지금 고른(고르는 중인) 격자가 이 자리의 것인지 */
function isAt(selection: SelectionState, point: LonLat): boolean {
  if (selection.status === "none" || typeof selection.target === "string") return false;
  return selection.target.lon === point.lon && selection.target.lat === point.lat;
}

interface AddressCardProps {
  match: AddressMatch;
  /** 여기서 고른 카드가 나타나면 제목으로 초점을 옮긴다. 옮긴 뒤 내린다. */
  focusRef: RefObject<boolean>;
  onClear: () => void;
}

export function AddressCard({ match, focusRef, onClear }: AddressCardProps) {
  const language = useLanguage();
  const selection = useMapStore((state) => state.selection);
  const title = useRef<HTMLHeadingElement>(null);
  const text = addressMessages.card;
  const { place } = match;
  const point = certainPoint(place);
  const atMark = point !== null && isAt(selection, point);

  useEffect(() => {
    if (!focusRef.current) return;
    focusRef.current = false;
    title.current?.focus();
  });

  function showCell(target: LonLat): void {
    // 누른 단추는 곧 사라진다. 좁은 화면에서는 이어서 열리는 격자 패널이 초점을 가져간다.
    title.current?.focus();
    void selectCell(target);
  }

  return (
    <section aria-label={text.region} className="mt-2 border-t border-line pt-2">
      {/* 초점 테두리(바깥 4px)가 아랫줄을 가리지 않게 아래를 띄운다. */}
      <h2 ref={title} tabIndex={-1} lang="ko" className="m-0 mb-1.5 text-[15px] font-semibold">
        {match.road_address}
      </h2>
      {match.building_name ? (
        <p lang="ko" className="m-0">
          {match.building_name}
        </p>
      ) : null}
      <p className="m-0 text-[13px] text-ink-2">
        {text.lot} <span lang="ko">{match.lot_address}</span>
      </p>
      {match.matched_lot ? (
        <p className="m-0 text-[13px] text-ink-2">
          {text.matchedLot} <span lang="ko">{match.matched_lot}</span>
        </p>
      ) : null}
      <p className="m-0 mt-1 text-[13px]">{mixedText(basisSentence(place), language)}</p>
      {place.source === "estimate" ? (
        <p className="m-0 mt-1 text-[13px]">{text.estimateNote(place.within_m ?? 0)}</p>
      ) : null}
      {atMark && selection.status === "ready" ? <p className="m-0 mt-1 text-[13px]">{text.cellSelected}</p> : null}
      <div className="mt-2 flex flex-wrap gap-1">
        {point && !atMark ? <Button onClick={() => showCell(point)}>{text.viewCell}</Button> : null}
        <Button onClick={onClear}>{text.clear}</Button>
      </div>
    </section>
  );
}
