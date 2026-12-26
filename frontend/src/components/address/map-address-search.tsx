"use client";

/**
 * 지도 왼쪽 위의 "주소로 찾기". 고른 주소의 카드를 함께 보이고, 건물의 자리를 알면 그 격자를 고른다.
 * 구역을 그리거나 고치는 동안에는 감추고, 찾던 요청과 펼친 결과는 버린다. 고른 주소의 카드와 지도의 표시는 남는다.
 */
import { useEffect, useRef } from "react";
import { DOCKED_QUERY, readMediaQuery } from "@/hooks/use-media-query";
import { certainPoint } from "@/lib/address/place";
import { useAddressStore } from "@/lib/address/store";
import type { AddressMatch } from "@/lib/api/addresses";
import { selectCell } from "@/lib/selection";
import { useMapStore } from "@/lib/store";
import { useDrawStore } from "@/lib/zone/draw-store";
import { AddressCard } from "./address-card";
import { AddressPicker, type AddressPickerHandle } from "./address-picker";

export function MapAddressSearch() {
  const drawing = useDrawStore((state) => state.session !== null);
  const mapFailed = useMapStore((state) => state.fatalError !== null);
  const match = useAddressStore((state) => state.choice?.match ?? null);
  const picker = useRef<AddressPickerHandle>(null);
  const focusCard = useRef(false);

  // 구역 칸에서 고르면 여기 펼친 결과를 닫고 그 주소의 카드를 보인다. 초점은 옮기지 않는다.
  useEffect(
    () =>
      useAddressStore.subscribe((state, previous) => {
        if (state.choice !== previous.choice && state.choice?.from === "zone") picker.current?.close();
      }),
    [],
  );

  // 늦게 온 답이 그리는 중인 지도를 옮기거나 격자를 고르지 않게 한다.
  useEffect(
    () =>
      useDrawStore.subscribe((state, previous) => {
        if (state.session !== null && previous.session === null) picker.current?.close();
      }),
    [],
  );

  function choose(found: AddressMatch): void {
    focusCard.current = true;
    useAddressStore.getState().choose(found, "map");
    const point = certainPoint(found.place);
    // 좁은 화면에서는 격자 패널이 지도를 덮으므로 저절로 고르지 않고 카드에 단추를 둔다.
    if (point && readMediaQuery(DOCKED_QUERY, true)) void selectCell(point);
  }

  function remove(): void {
    useAddressStore.getState().clear();
    picker.current?.focus();
  }

  if (mapFailed) return null;
  return (
    <div
      hidden={drawing}
      data-testid="map-address-search"
      className="pointer-events-auto w-full max-w-[320px] self-start rounded-[3px] border border-line bg-surface p-2 shadow-md"
    >
      <AddressPicker ref={picker} onChoose={choose}>
        {match ? <AddressCard key={match.id} match={match} focusRef={focusCard} onClear={remove} /> : null}
      </AddressPicker>
    </div>
  );
}
