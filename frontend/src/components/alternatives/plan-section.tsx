"use client";

/** 계획 고르기와 관리: 새 계획, 이름과 메모, 파일로 내보내기·불러오기, 지우기, 읽지 못한 계획. */
import { useId, useRef, useState, type ChangeEvent } from "react";
import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import { SelectField } from "@/components/zone/field";
import type { ImportFailure } from "@/lib/alternatives/file";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { MAX_MEMO_LENGTH, type Plan } from "@/lib/alternatives/model";
import type { UnreadablePlan } from "@/lib/alternatives/storage";
import { useLanguage } from "@/lib/i18n/language";
import { downloadFile } from "@/lib/zone/geojson/download";
import { Confirm } from "./confirm";
import { NameField } from "./name-field";

/** 불러오지 않은 까닭. 문장은 그릴 때 지금 언어로 만든다. */
export type PlanImportFailure = ImportFailure | { reason: "full" };

export function importFailureSentence(failure: PlanImportFailure): string {
  const words = text.importing;
  if (failure.reason !== "badShape" && failure.reason !== "limits") return words[failure.reason];
  const { version, alternative, zone } = failure.place;
  const parts = [
    version === null ? null : words.version(version),
    alternative === null ? null : words.alternative(alternative),
    zone === null ? null : words.zone(zone),
  ].filter((part) => part !== null);
  return parts.length === 0 ? words[failure.reason] : `${words[failure.reason]} ${words.where(parts.join(", "))}`;
}

interface PlanSectionProps {
  plans: readonly Plan[];
  plan: Plan | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  /** 지금 열린 고르기가 새 계획의 것인지 */
  adding: boolean;
  onImport: (file: File) => void;
  importFailure: PlanImportFailure | null;
  onExport: () => void;
  exportFailed: boolean;
  onRemove: () => void;
  onRename: (name: string) => void;
  onMemo: (memo: string) => void;
}

export function PlanSection(props: PlanSectionProps) {
  const { plans, plan, onSelect, onNew, adding, onImport, importFailure, onExport, exportFailed, onRemove } = props;
  const language = useLanguage();
  const selectId = useId();
  const nameId = useId();
  const memoId = useId();
  const input = useRef<HTMLInputElement>(null);
  /** 지우기를 묻는 계획. 다른 계획을 고르면 묻지 않는다. */
  const [asking, setAsking] = useState<string | null>(null);

  function pick(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    // 고친 파일을 같은 이름으로 다시 골라도 알 수 있게 비운다.
    event.target.value = "";
    if (file) onImport(file);
  }

  return (
    <section aria-label={text.plan.select} className="mt-3 rounded-[3px] border border-line bg-surface p-3 print:hidden">
      <div className="flex flex-wrap items-end gap-2">
        {plans.length > 0 ? (
          <div className="min-w-0 basis-full sm:basis-64">
            <SelectField id={selectId} label={text.plan.select} value={plan?.id ?? ""} onChange={onSelect}>
              {plans.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </SelectField>
          </div>
        ) : null}
        {plans.length > 0 ? (
          <Button data-focus="new-plan" aria-expanded={adding} onClick={onNew}>
            {text.plan.create}
          </Button>
        ) : null}
        {plan ? <Button onClick={onExport}>{text.plan.export}</Button> : null}
        <Button data-focus="import" onClick={() => input.current?.click()}>
          {text.plan.import}
        </Button>
        {/* 파일 고르기 창은 위의 단추가 연다. 숨은 입력은 자리를 차지하지 않는다. */}
        <input ref={input} type="file" accept=".json,application/json" hidden onChange={pick} />
        {plan ? (
          <Button data-focus="remove-plan" onClick={() => setAsking(plan.id)}>
            {text.plan.remove}
          </Button>
        ) : null}
      </div>
      {plan && asking === plan.id ? (
        <Confirm
          message={text.plan.removeConfirm(plan.name)}
          confirmLabel={text.plan.confirmRemove}
          cancelLabel={text.plan.cancel}
          onConfirm={() => {
            setAsking(null);
            onRemove();
          }}
          onCancel={() => setAsking(null)}
        />
      ) : null}
      {importFailure ? (
        <div role="alert" className="mt-2">
          <Notice tone="warn">
            <p className="m-0">{importFailureSentence(importFailure)}</p>
          </Notice>
        </div>
      ) : null}
      {exportFailed ? (
        <div role="alert" className="mt-2">
          <Notice tone="warn">
            <p className="m-0">{text.plan.exportFailed}</p>
          </Notice>
        </div>
      ) : null}
      {plan ? (
        <div key={plan.id} className="mt-2 grid gap-2 md:grid-cols-[minmax(0,18rem)_1fr]">
          <NameField id={nameId} label={text.plan.name} value={plan.name} onCommit={props.onRename} />
          <div className="min-w-0">
            <label htmlFor={memoId} className="block text-[13px] text-ink-2">
              {text.plan.memo}
            </label>
            <textarea
              id={memoId}
              rows={2}
              maxLength={MAX_MEMO_LENGTH}
              value={plan.memo}
              lang={plan.memo && language === "en" && /[가-힣]/.test(plan.memo) ? "ko" : undefined}
              aria-describedby={`${memoId}-note`}
              onChange={(event) => props.onMemo(event.target.value)}
              className="mt-0.5 min-h-8 w-full resize-y rounded-[3px] border border-line bg-surface px-2 py-1 text-[14px]"
            />
            <p id={`${memoId}-note`} className="m-0 text-[13px] text-ink-2">
              {text.plan.memoNote}
            </p>
          </div>
        </div>
      ) : null}
    </section>
  );
}

/** 저장해 둔 글을 읽지 못한 계획. 지우지 않고 원래 글을 파일로 받거나 지우게 한다. */
export function UnreadablePlans({
  plans,
  onRemove,
}: {
  plans: readonly UnreadablePlan[];
  onRemove: (key: string) => void;
}) {
  useLanguage();
  const [asking, setAsking] = useState<string | null>(null);
  if (plans.length === 0) return null;
  return (
    <div className="mt-3 print:hidden">
      <Notice tone="warn" title={text.unreadable.title(plans.length)}>
        <p className="m-0">{text.unreadable.note}</p>
        <ul className="m-0 mt-1 list-none p-0">
          {plans.map((item, index) => {
            const order = index + 1;
            return (
              <li key={item.key} className="mt-1">
                <div className="flex flex-wrap items-center gap-1">
                  <span className="mr-1">{text.unreadable.item(order)}</span>
                  <Button
                    aria-label={text.unreadable.downloadName(order)}
                    onClick={() => downloadFile(item.raw, `chigis-plan-unreadable-${order}.json`, "application/json")}
                  >
                    {text.unreadable.download}
                  </Button>
                  <Button aria-label={text.unreadable.removeName(order)} onClick={() => setAsking(item.key)}>
                    {text.unreadable.remove}
                  </Button>
                </div>
                {asking === item.key ? (
                  <Confirm
                    message={text.unreadable.removeConfirm(order)}
                    confirmLabel={text.unreadable.remove}
                    cancelLabel={text.plan.cancel}
                    onConfirm={() => {
                      setAsking(null);
                      onRemove(item.key);
                    }}
                    onCancel={() => setAsking(null)}
                  />
                ) : null}
              </li>
            );
          })}
        </ul>
      </Notice>
    </div>
  );
}
