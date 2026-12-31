"use client";

/**
 * 대안 고치기: 이름, 주변 거리, 구역마다 이름·조건·빼기, 지도의 구역 더하기, 모든 구역에 같은 조건 넣기.
 * 고친 것은 바로 반영하고 "닫기"만 있다. 좁은 화면에서는 화면 전체를 쓴다.
 */
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";
import { Button } from "@/components/button";
import { ConditionFields } from "@/components/zone/condition-form";
import { TextField } from "@/components/zone/field";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { MAX_ALTERNATIVE_ZONES, type Alternative, type PlanZone } from "@/lib/alternatives/model";
import { planZoneOf } from "@/lib/alternatives/operations";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import {
  emptyConditionForm,
  parseConditions,
  type ConditionField,
  type ConditionForm,
  type FieldErrors,
} from "@/lib/zone/conditions";
import { zoneMessages } from "@/lib/zone/messages";
import type { ZoneRecord } from "@/lib/zone/record";
import { NameField } from "./name-field";

/** 모든 구역에 넣을 수 있는 칸(주변 거리는 대안마다 하나라 뺀다) */
const BULK_FIELDS: readonly ConditionField[] = [
  "developmentType",
  "buildingArea",
  "infrastructureArea",
  "floorsAbove",
  "floorsBelow",
  "excavationDepth",
];

/** 입력 칸의 오류. 주변 거리와 개발 유형은 따로 정해 넣는다. */
function errorsOf(form: ConditionForm): FieldErrors {
  const parsed = parseConditions(form);
  return parsed.ok ? {} : parsed.errors;
}

const bufferError = (buffer: string) =>
  errorsOf({ ...emptyConditionForm(), developmentType: "other", buffer }).buffer;

const emptyBulk = (): ConditionForm => ({ ...emptyConditionForm(), buffer: "" });

interface ZoneEditorProps {
  zone: PlanZone;
  order: number;
  last: boolean;
  onChange: (change: (zone: PlanZone) => PlanZone) => void;
  onRemove: () => void;
}

function ZoneEditor({ zone, order, last, onChange, onRemove }: ZoneEditorProps) {
  const language = useLanguage();
  const id = useId();
  const reasonId = `${id}-last`;
  const errors = errorsOf({ ...zone.form, buffer: "" });
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-2 rounded-[3px] border border-line p-2">
      <legend className="px-1 font-semibold wrap-anywhere">{mixedText(zone.name, language)}</legend>
      <NameField
        id={`${id}-name`}
        label={text.edit.zoneName}
        value={zone.name}
        onCommit={(name) => onChange((current) => ({ ...current, name }))}
      />
      <ConditionFields
        prefix={id}
        form={zone.form}
        buffer={false}
        errorOf={(field) => errors[field]}
        onChange={(field, value) => onChange((current) => ({ ...current, form: { ...current.form, [field]: value } }))}
      />
      <div>
        <Button
          data-focus={`remove-zone:${order}`}
          aria-label={text.edit.removeZoneName(zone.name)}
          aria-disabled={last || undefined}
          aria-describedby={last ? reasonId : undefined}
          className="aria-disabled:cursor-not-allowed aria-disabled:opacity-70"
          onClick={() => {
            if (!last) onRemove();
          }}
        >
          {text.edit.removeZone}
        </Button>
        {last ? (
          <p id={reasonId} className="m-0 mt-1 text-[13px] text-ink-2">
            {text.edit.lastZone}
          </p>
        ) : null}
      </div>
    </fieldset>
  );
}

function AddFromMap({
  mapZones,
  room,
  onAdd,
}: {
  mapZones: readonly ZoneRecord[];
  room: number;
  onAdd: (zones: ZoneRecord[]) => void;
}) {
  const language = useLanguage();
  const headingId = useId();
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const selected = mapZones.filter((zone) => chosen.has(zone.id)).slice(0, room);
  const full = selected.length >= room;

  function toggle(id: string) {
    setChosen((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }

  return (
    <section aria-labelledby={headingId} className="border-t-2 border-line pt-3">
      <h3 id={headingId} className="m-0 text-[14px] font-semibold">
        {text.edit.addHeading}
      </h3>
      {room <= 0 ? <p className="m-0 mt-1">{text.edit.zonesFull}</p> : null}
      {mapZones.length === 0 ? (
        <p className="m-0 mt-1">{text.edit.noMapZones}</p>
      ) : (
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (selected.length === 0) return;
            onAdd(selected);
            setChosen(new Set());
          }}
        >
          <ul className="m-0 mt-1 grid list-none gap-x-4 p-0 sm:grid-cols-2 lg:grid-cols-3">
            {mapZones.map((zone) => (
              <li key={zone.id} className="min-w-0">
                <label className="flex min-h-8 cursor-pointer items-start gap-2 py-1 has-[:disabled]:cursor-not-allowed">
                  <input
                    type="checkbox"
                    checked={selected.includes(zone)}
                    disabled={full && !selected.includes(zone)}
                    onChange={() => toggle(zone.id)}
                    className="mt-0.5 size-4 shrink-0 accent-accent"
                  />
                  <span className="min-w-0 wrap-anywhere">{mixedText(zone.name, language)}</span>
                </label>
              </li>
            ))}
          </ul>
          {/* 더한 뒤에도 초점이 남도록 `disabled` 대신 `aria-disabled`를 쓴다. */}
          <Button
            type="submit"
            aria-disabled={selected.length === 0 || undefined}
            className="mt-1 aria-disabled:cursor-not-allowed aria-disabled:opacity-70"
          >
            {text.edit.addButton}
          </Button>
        </form>
      )}
    </section>
  );
}

type BulkOutcome = { kind: "applied"; count: number } | { kind: "nothing" };

function ApplyToAll({ zones, onApply }: { zones: number; onApply: (values: Partial<ConditionForm>) => void }) {
  const id = useId();
  const headingId = `${id}-heading`;
  const [form, setForm] = useState<ConditionForm>(emptyBulk);
  const [tried, setTried] = useState(false);
  const [outcome, setOutcome] = useState<BulkOutcome | null>(null);
  const filled = BULK_FIELDS.filter((field) => form[field].trim() !== "");
  const errors = errorsOf({ ...form, developmentType: form.developmentType || "other" });

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (filled.length === 0) {
      setOutcome({ kind: "nothing" });
      return;
    }
    const first = filled.find((field) => errors[field]);
    if (first) {
      setOutcome(null);
      document.getElementById(`${id}-${first}`)?.focus();
      return;
    }
    onApply(Object.fromEntries(filled.map((field) => [field, form[field]])) as Partial<ConditionForm>);
    setOutcome({ kind: "applied", count: zones });
  }

  return (
    <section aria-labelledby={headingId} className="border-t-2 border-line pt-3">
      <h3 id={headingId} className="m-0 text-[14px] font-semibold">
        {text.edit.applyHeading}
      </h3>
      <p className="m-0 mt-1 text-[13px] text-ink-2">{text.edit.applyNote}</p>
      <form noValidate onSubmit={submit} className="mt-2 flex max-w-md flex-col gap-2">
        <ConditionFields
          prefix={id}
          form={form}
          buffer={false}
          errorOf={(field) => (tried && form[field].trim() !== "" ? errors[field] : undefined)}
          onChange={(field, value) => {
            setOutcome(null);
            setForm((current) => ({ ...current, [field]: value }));
          }}
        />
        <div>
          <Button type="submit">{text.edit.apply}</Button>
          <p role="status" className="m-0 mt-1 text-[13px]">
            {outcome?.kind === "applied"
              ? text.edit.applied(outcome.count)
              : outcome?.kind === "nothing"
                ? text.edit.nothingToApply
                : ""}
          </p>
        </div>
      </form>
    </section>
  );
}

interface EditDialogProps {
  alternative: Alternative;
  mapZones: readonly ZoneRecord[];
  onChange: (change: (alternative: Alternative) => Alternative) => void;
  onClose: () => void;
}

export function EditDialog({ alternative, mapZones, onChange, onClose }: EditDialogProps) {
  const language = useLanguage();
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const titleId = useId();
  const bufferId = useId();
  const nameId = useId();
  /** 구역을 뺀 뒤 초점을 둘 자리 */
  const focusZone = useRef<number | null>(null);

  useEffect(() => {
    const node = dialog.current;
    // 개발 모드에서 효과가 두 번 실행돼도 열린 대화상자를 다시 열지 않는다.
    if (node && !node.open) node.showModal();
    heading.current?.focus();
  }, []);

  // 뺀 구역의 단추는 사라지므로 그 자리에 온 구역(없으면 앞 구역)의 단추로 옮긴다.
  useEffect(() => {
    const order = focusZone.current;
    if (order === null) return;
    focusZone.current = null;
    dialog.current?.querySelector<HTMLElement>(`[data-focus="remove-zone:${order}"]`)?.focus();
  });

  const changeZone = (zoneId: string) => (change: (zone: PlanZone) => PlanZone) =>
    onChange((current) => ({
      ...current,
      zones: current.zones.map((zone) => (zone.id === zoneId ? change(zone) : zone)),
    }));

  return createPortal(
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onClose={onClose}
      // Esc는 대화상자만 닫는다.
      onKeyDown={(event) => {
        if (event.key === "Escape") event.stopPropagation();
      }}
      className="m-auto max-h-[calc(100dvh-1rem)] w-[calc(100%-1rem)] max-w-[60rem] overflow-y-auto rounded-[3px] border border-line bg-surface p-0 text-ink shadow-lg backdrop:bg-ink/40 max-sm:m-0 max-sm:h-dvh max-sm:max-h-dvh max-sm:w-full max-sm:max-w-full max-sm:rounded-none max-sm:border-0 print:hidden"
    >
      <div className="sticky top-0 z-20 flex min-h-12 items-center justify-between gap-2 border-b border-line bg-surface px-3 py-1">
        <h2 id={titleId} ref={heading} tabIndex={-1} className="m-0 min-w-0 text-[15px] font-semibold wrap-anywhere">
          {mixedText(text.edit.title(alternative.name), language)}
        </h2>
        <Button onClick={() => dialog.current?.close()}>{text.edit.close}</Button>
      </div>
      <div className="flex flex-col gap-3 px-3 pb-4 pt-3">
        <div className="grid gap-2 sm:grid-cols-2">
          <NameField
            id={nameId}
            label={text.edit.name}
            value={alternative.name}
            onCommit={(name) => onChange((current) => ({ ...current, name }))}
          />
          <TextField
            id={bufferId}
            label={zoneMessages.conditions.buffer}
            value={alternative.buffer}
            inputMode="numeric"
            error={bufferError(alternative.buffer)}
            note={zoneMessages.conditions.bufferNote}
            onChange={(buffer) => onChange((current) => ({ ...current, buffer }))}
          />
        </div>
        <section aria-label={text.edit.zones} className="border-t-2 border-line pt-3">
          <h3 className="m-0 mb-2 text-[14px] font-semibold">{text.edit.zones}</h3>
          <div className="grid items-start gap-2 sm:grid-cols-2">
            {alternative.zones.map((zone, order) => (
              <ZoneEditor
                key={zone.id}
                zone={zone}
                order={order}
                last={alternative.zones.length === 1}
                onChange={changeZone(zone.id)}
                onRemove={() => {
                  focusZone.current = Math.min(order, alternative.zones.length - 2);
                  onChange((current) => ({ ...current, zones: current.zones.filter((item) => item.id !== zone.id) }));
                }}
              />
            ))}
          </div>
        </section>
        <AddFromMap
          mapZones={mapZones}
          room={MAX_ALTERNATIVE_ZONES - alternative.zones.length}
          onAdd={(records) =>
            onChange((current) => ({
              ...current,
              zones: [...current.zones, ...records.map(planZoneOf)].slice(0, MAX_ALTERNATIVE_ZONES),
            }))
          }
        />
        <ApplyToAll
          zones={alternative.zones.length}
          onApply={(values) =>
            onChange((current) => ({
              ...current,
              zones: current.zones.map((zone) => ({ ...zone, form: { ...zone.form, ...values } })),
            }))
          }
        />
      </div>
    </dialog>,
    document.body,
  );
}
