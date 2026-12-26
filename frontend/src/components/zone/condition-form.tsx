"use client";

import { useId, type FormEvent } from "react";
import { Button } from "@/components/button";
import { useLanguage } from "@/lib/i18n/language";
import {
  DEVELOPMENT_TYPES,
  isDevelopmentType,
  parseConditions,
  type ConditionField,
  type FieldErrors,
} from "@/lib/zone/conditions";
import { DEVELOPMENT_TYPE_LABELS, zoneMessages } from "@/lib/zone/messages";
import type { ZoneRecord } from "@/lib/zone/record";
import { failureSentence, useZoneStore } from "@/lib/zone/store";
import { SelectField, TextField } from "./field";
import { foreignLang } from "./server-text";

const messages = zoneMessages.conditions;

const ORDER: readonly ConditionField[] = [
  "developmentType",
  "buildingArea",
  "infrastructureArea",
  "floorsAbove",
  "floorsBelow",
  "excavationDepth",
  "buffer",
];

export function ConditionsForm({ zone, onAnalyze }: { zone: ZoneRecord; onAnalyze: () => void }) {
  const language = useLanguage();
  const prefix = useId();
  const assumptionId = `${prefix}-assumption`;
  const revealed = useZoneStore((state) => state.revealed[zone.id] ?? false);
  const pending = useZoneStore((state) => state.pendingId === zone.id);
  const failure = useZoneStore((state) => state.failures[zone.id]);
  const setCondition = useZoneStore((state) => state.setCondition);

  const parsed = parseConditions(zone.form);
  const all: FieldErrors = parsed.ok ? {} : parsed.errors;
  // 오류는 분석을 눌러 본 뒤에 보인다. 칸을 떠날 때 보이면 아래의 버튼이 밀려 첫 누름이 먹히지 않는다.
  const errorOf = (field: ConditionField) => (revealed ? all[field] : undefined);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    const first = ORDER.find((field) => all[field]);
    if (first) document.getElementById(`${prefix}-${first}`)?.focus();
    onAnalyze();
  }

  const text = (
    field: Exclude<ConditionField, "developmentType">,
    label: string,
    extra: { note?: string; describedBy?: string; inputMode?: "numeric" } = {},
  ) => (
    <TextField
      id={`${prefix}-${field}`}
      label={label}
      value={zone.form[field]}
      onChange={(value) => setCondition(zone.id, field, value)}
      error={errorOf(field)}
      {...extra}
    />
  );

  return (
    <form onSubmit={submit} noValidate className="mt-3 flex flex-col gap-2">
      <h3 className="m-0 text-[14px] font-semibold">{messages.heading}</h3>
      <SelectField
        id={`${prefix}-developmentType`}
        label={messages.type}
        value={zone.form.developmentType}
        onChange={(value) => setCondition(zone.id, "developmentType", isDevelopmentType(value) ? value : "")}
        error={errorOf("developmentType")}
      >
        <option value="">{messages.typePlaceholder}</option>
        {DEVELOPMENT_TYPES.map((type) => (
          <option key={type} value={type}>
            {DEVELOPMENT_TYPE_LABELS[type]}
          </option>
        ))}
      </SelectField>
      {text("buildingArea", messages.buildingArea, { describedBy: assumptionId })}
      {text("infrastructureArea", messages.infrastructureArea, { describedBy: assumptionId })}
      <p id={assumptionId} className="m-0 text-[13px] text-ink-2">
        {messages.areaAssumption}
      </p>
      <div>
        <div className="grid grid-cols-2 items-start gap-2">
          {text("floorsAbove", messages.floorsAbove, { inputMode: "numeric" })}
          {text("floorsBelow", messages.floorsBelow, { inputMode: "numeric" })}
        </div>
        <p className="m-0 mt-0.5 text-[13px] text-ink-2">{messages.floorsNote}</p>
      </div>
      {text("excavationDepth", messages.depth, { note: messages.depthNote })}
      {text("buffer", messages.buffer, { note: messages.bufferNote, inputMode: "numeric" })}
      <Button type="submit" variant="primary" aria-busy={pending}>
        {pending ? messages.analyzing : messages.analyze}
      </Button>
      <p role="status" className={pending ? "m-0 text-[13px] text-ink-2" : "sr-only"}>
        {pending ? messages.analyzingNote : ""}
      </p>
      {failure ? (
        <div role="alert" className="rounded-[3px] border border-warn-ink/40 bg-warn-soft px-3 py-2 text-warn-ink">
          <p className="m-0" lang={foreignLang(failureSentence(failure), language)}>
            {failureSentence(failure)}
          </p>
          {failure.reason ? (
            <p className="m-0" lang={foreignLang(failure.reason, language)}>
              {failure.reason}
            </p>
          ) : null}
          {failure.retryable ? (
            <Button onClick={() => submit()} className="mt-2">
              {zoneMessages.failure.retry}
            </Button>
          ) : null}
        </div>
      ) : null}
    </form>
  );
}
