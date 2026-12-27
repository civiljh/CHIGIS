"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { AddressPicker, type AddressPickerHandle } from "@/components/address/address-picker";
import { Button } from "@/components/button";
import { addressMessages } from "@/lib/address/messages";
import { useAddressStore } from "@/lib/address/store";
import type { Bounds, LonLat } from "@/lib/api";
import type { AddressMatch } from "@/lib/api/addresses";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { parseCoordinates, type CoordinateField, type CoordinateFill } from "@/lib/zone/coordinates";
import { useDrawStore } from "@/lib/zone/draw-store";
import { rectangleAround } from "@/lib/zone/geometry";
import { zoneMessages } from "@/lib/zone/messages";
import { useZoneStore } from "@/lib/zone/store";
import { TextField } from "./field";

const messages = zoneMessages.coordinates;
const ORDER: readonly CoordinateField[] = ["lon", "lat", "width", "height"];
/** 소수 여섯째 자리는 약 0.1m다. */
const CENTER_DIGITS = 6;

function filledSentence(filled: CoordinateFill): string {
  const text = addressMessages.zone;
  if (filled.kind === "area") return text.areaOnly(filled.area);
  return filled.kind === "estimate" ? text.estimated(filled.label, filled.meters) : text.filled(filled.label);
}

interface CoordinateFieldsProps {
  bounds: Bounds;
  getMapCenter: () => LonLat | null;
  /** 구역을 더 만들 수 없음 */
  full: boolean;
  onCreated: () => void;
}

export function CoordinateFields({ bounds, getMapCenter, full, onCreated }: CoordinateFieldsProps) {
  const language = useLanguage();
  const prefix = useId();
  const form = useZoneStore((state) => state.coordinates);
  const setCoordinate = useZoneStore((state) => state.setCoordinate);
  const addZones = useZoneStore((state) => state.addZones);
  const [centerMissing, setCenterMissing] = useState(false);
  const submitted = useZoneStore((state) => state.coordinatesSubmitted);
  const filled = useZoneStore((state) => state.coordinateFill);
  const useAsName = useZoneStore((state) => state.coordinateUseAsName);
  const keepInput = useZoneStore((state) => state.keepInput);
  const setSubmitted = (coordinatesSubmitted: boolean) => keepInput({ coordinatesSubmitted });
  const setFilled = (coordinateFill: CoordinateFill | null) => keepInput({ coordinateFill });
  const setUseAsName = (coordinateUseAsName: boolean) => keepInput({ coordinateUseAsName });
  const note = useRef<HTMLParagraphElement>(null);
  const focusNote = useRef(false);
  const picker = useRef<AddressPickerHandle>(null);

  const parsed = parseCoordinates(form, bounds);
  const errors = submitted && !parsed.ok ? parsed.errors : {};

  // 결과 목록의 누른 단추는 곧 사라지므로 채운 문장으로 초점을 옮긴다.
  // 찾는 중에 그리기나 모양 고치기를 시작하면, 늦게 온 답이 지도를 옮기지 않게 버린다(지도 위 찾기와 같다).
  useEffect(
    () =>
      useDrawStore.subscribe((state, previous) => {
        if (state.session !== null && previous.session === null) picker.current?.close();
      }),
    [],
  );

  useEffect(() => {
    if (!focusNote.current || !filled) return;
    focusNote.current = false;
    note.current?.focus();
  }, [filled]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!parsed.ok) {
      setSubmitted(true);
      const first = ORDER.find((field) => parsed.errors[field]);
      document.getElementById(`${prefix}-${first}`)?.focus();
      return;
    }
    const name = filled && filled.kind !== "area" && useAsName ? filled.label : null;
    // 이름이 저장 규칙에 맞지 않으면 저장소가 기본 이름을 붙인다.
    const [added] = addZones([
      { name, geometry: rectangleAround(parsed.center, parsed.widthM, parsed.heightM), form: null },
    ]);
    if (added === undefined) return;
    setSubmitted(false);
    setFilled(null);
    onCreated();
  }

  function fillCenter() {
    const center = getMapCenter();
    setCenterMissing(center === null);
    if (center === null) return;
    setFilled(null);
    setCoordinate("lon", center.lon.toFixed(CENTER_DIGITS));
    setCoordinate("lat", center.lat.toFixed(CENTER_DIGITS));
  }

  /** 범위만 아는 주소는 좌표를 채우지 않고 까닭을 알린다. 앞의 좌표는 이 주소의 것이 아니므로 비운다. */
  function fillFrom({ road_address, place }: AddressMatch): CoordinateFill {
    setCenterMissing(false);
    if (place.lon === null || place.lat === null) {
      setCoordinate("lon", "");
      setCoordinate("lat", "");
      return { kind: "area", area: place.area_name ?? "" };
    }
    setCoordinate("lon", place.lon.toFixed(CENTER_DIGITS));
    setCoordinate("lat", place.lat.toFixed(CENTER_DIGITS));
    setUseAsName(true);
    return place.source === "estimate"
      ? { kind: "estimate", label: road_address, meters: place.within_m ?? 0 }
      : { kind: "point", label: road_address };
  }

  // 여기서 고를 때는 격자를 고르지 않는다. 구역 패널이 격자 패널로 바뀌면 안 된다.
  function chooseAddress(match: AddressMatch) {
    useAddressStore.getState().choose(match, "zone");
    focusNote.current = true;
    setFilled(fillFrom(match));
  }

  const field = (name: CoordinateField, label: string) => (
    <TextField
      id={`${prefix}-${name}`}
      label={label}
      value={form[name]}
      onChange={(value) => {
        setCoordinate(name, value);
        // 손으로 고친 좌표는 그 주소의 것이 아니다.
        if (name === "lon" || name === "lat") setFilled(null);
      }}
      error={errors[name]}
    />
  );

  return (
    <div>
      <p className="m-0 mb-2 text-[13px] text-ink-2">{messages.hint}</p>
      {/* 주소 칸의 Enter가 구역을 만들지 않게 form 밖에 둔다. */}
      <div className="mb-3">
        <AddressPicker ref={picker} onChoose={chooseAddress} />
      </div>
      <form onSubmit={submit} noValidate>
        {/* 채우면 초점을 이 문장으로 옮겨 읽게 한다. */}
        <p
          ref={note}
          tabIndex={-1}
          className={filled ? `m-0 mb-1 text-[13px] ${filled.kind === "area" ? "text-warn-ink" : ""}` : "sr-only"}
        >
          {filled ? mixedText(filledSentence(filled), language) : ""}
        </p>
        {filled && filled.kind !== "area" ? (
          <label className="mb-2 flex min-h-8 cursor-pointer items-center gap-2 text-[13px]">
            <input
              type="checkbox"
              checked={useAsName}
              onChange={(event) => setUseAsName(event.target.checked)}
              className="size-4 shrink-0 accent-accent"
            />
            <span className="min-w-0 break-words">{mixedText(addressMessages.zone.useName(filled.label), language)}</span>
          </label>
        ) : null}
        <div className="grid grid-cols-2 items-start gap-2">
          {field("lon", messages.lon)}
          {field("lat", messages.lat)}
        </div>
        <Button onClick={fillCenter} className="mt-2">
          {messages.fill}
        </Button>
        <p role="status" className={centerMissing ? "m-0 mt-1 text-[13px] text-warn-ink" : "sr-only"}>
          {centerMissing ? messages.noCenter : ""}
        </p>
        <div className="mt-2 grid grid-cols-2 items-start gap-2">
          {field("width", messages.width)}
          {field("height", messages.height)}
        </div>
        <Button type="submit" disabled={full} className="mt-2">
          {messages.create}
        </Button>
      </form>
    </div>
  );
}
