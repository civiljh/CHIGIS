"use client";

import { useId, useState, type FormEvent } from "react";
import { Button } from "@/components/button";
import type { Bounds, LonLat } from "@/lib/api";
import { parseCoordinates, type CoordinateField } from "@/lib/zone/coordinates";
import { rectangleAround } from "@/lib/zone/geometry";
import { zoneMessages } from "@/lib/zone/messages.ko";
import { useZoneStore } from "@/lib/zone/store";
import { TextField } from "./field";

const messages = zoneMessages.coordinates;
const ORDER: readonly CoordinateField[] = ["lon", "lat", "width", "height"];
/** 소수 여섯째 자리는 약 0.1m다. */
const CENTER_DIGITS = 6;

interface CoordinateFieldsProps {
  bounds: Bounds;
  getMapCenter: () => LonLat | null;
  /** 구역을 더 만들 수 없음 */
  full: boolean;
  onCreated: () => void;
}

export function CoordinateFields({ bounds, getMapCenter, full, onCreated }: CoordinateFieldsProps) {
  const prefix = useId();
  const form = useZoneStore((state) => state.coordinates);
  const setCoordinate = useZoneStore((state) => state.setCoordinate);
  const addZone = useZoneStore((state) => state.addZone);
  const [submitted, setSubmitted] = useState(false);
  const [centerMissing, setCenterMissing] = useState(false);

  const parsed = parseCoordinates(form, bounds);
  const errors = submitted && !parsed.ok ? parsed.errors : {};

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!parsed.ok) {
      setSubmitted(true);
      const first = ORDER.find((field) => parsed.errors[field]);
      document.getElementById(`${prefix}-${first}`)?.focus();
      return;
    }
    if (addZone(rectangleAround(parsed.center, parsed.widthM, parsed.heightM)) === null) return;
    setSubmitted(false);
    onCreated();
  }

  function fillCenter() {
    const center = getMapCenter();
    setCenterMissing(center === null);
    if (center === null) return;
    setCoordinate("lon", center.lon.toFixed(CENTER_DIGITS));
    setCoordinate("lat", center.lat.toFixed(CENTER_DIGITS));
  }

  const field = (name: CoordinateField, label: string) => (
    <TextField
      id={`${prefix}-${name}`}
      label={label}
      value={form[name]}
      onChange={(value) => setCoordinate(name, value)}
      error={errors[name]}
    />
  );

  return (
    <form onSubmit={submit} noValidate>
      <p className="m-0 mb-2 text-[13px] text-ink-2">{messages.hint}</p>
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
  );
}
