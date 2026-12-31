"use client";

/** 버전 남기기, 보기, 되돌리기. 버전은 그때의 대안과 결과, 기준안을 통째로 남긴 것이다. */
import { useId, useState } from "react";
import { Button } from "@/components/button";
import { TextField } from "@/components/zone/field";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { MAX_VERSIONS, type PlanVersion } from "@/lib/alternatives/model";
import { nextVersionName, oldestVersion } from "@/lib/alternatives/operations";
import { formatDateTime } from "@/lib/format";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { isValidName } from "@/lib/zone/record";
import { Confirm } from "./confirm";

interface VersionPanelProps {
  versions: readonly PlanVersion[];
  viewingId: string | null;
  /** 지금 값이 아니어서 결과 없이 남을 대안의 수 */
  withoutResult: number;
  onSave: (name: string) => void;
  onView: (id: string | null) => void;
  onRestore: (id: string) => void;
}

type Asking = { kind: "save" } | { kind: "restore"; id: string };

export function VersionPanel({ versions, viewingId, withoutResult, onSave, onView, onRestore }: VersionPanelProps) {
  const language = useLanguage();
  const headingId = useId();
  const nameId = useId();
  /** 고치지 않았으면 null이고 다음 번호의 이름을 쓴다. */
  const [draft, setDraft] = useState<string | null>(null);
  const [asking, setAsking] = useState<Asking | null>(null);
  const name = draft ?? nextVersionName(versions);
  const valid = isValidName(name);
  const oldest = versions.length >= MAX_VERSIONS ? oldestVersion(versions) : undefined;

  function save() {
    onSave(name.trim());
    setDraft(null);
    setAsking(null);
  }

  const question = [
    withoutResult > 0 ? text.versions.withoutResult(withoutResult) : null,
    oldest ? text.versions.full(oldest.name) : null,
  ]
    .filter((sentence) => sentence !== null)
    .join(" ");

  return (
    <section aria-labelledby={headingId} className="rounded-[3px] border border-line bg-surface p-2 print:hidden">
      <h2 id={headingId} className="m-0 text-[14px] font-semibold">
        {text.versions.title}
      </h2>
      {viewingId === null ? (
        <form
          noValidate
          className="mt-1"
          onSubmit={(event) => {
            event.preventDefault();
            if (!valid) return;
            if (question) setAsking({ kind: "save" });
            else save();
          }}
        >
          <TextField
            id={nameId}
            label={text.versions.nameLabel}
            value={name}
            onChange={setDraft}
            error={valid ? undefined : text.plan.nameRule}
            inputMode="text"
          />
          <Button type="submit" data-focus="save-version" className="mt-1 h-auto! min-h-8 whitespace-normal! py-1">
            {text.versions.save}
          </Button>
          {asking?.kind === "save" ? (
            <Confirm
              message={question}
              confirmLabel={oldest ? text.versions.confirmFull : text.versions.confirmSave}
              cancelLabel={text.versions.cancel}
              onConfirm={save}
              onCancel={() => setAsking(null)}
            />
          ) : null}
        </form>
      ) : null}
      {versions.length === 0 ? (
        <p className="m-0 mt-2 text-[13px] text-ink-2">{text.versions.empty}</p>
      ) : (
        <ul className="m-0 mt-2 max-h-80 list-none overflow-y-auto p-0">
          {[...versions].reverse().map((version) => (
            <li key={version.id} className="border-t border-line py-1.5 first:border-t-0">
              <p className="m-0 font-medium wrap-anywhere">{mixedText(version.name, language)}</p>
              <p className="m-0 text-[12px] text-ink-2">
                {text.versions.savedAt(formatDateTime(version.savedAt))} ·{" "}
                {text.versions.count(version.alternatives.length)}
              </p>
              {version.fromFile ? <p className="m-0 text-[12px] text-warn-ink">{text.versions.fromFile}</p> : null}
              <div className="mt-1 flex flex-wrap gap-1">
                <Button
                  data-focus={`version:${version.id}`}
                  aria-label={text.alternative.buttonName(text.versions.view, version.name)}
                  variant={viewingId === version.id ? "selected" : "secondary"}
                  aria-pressed={viewingId === version.id}
                  onClick={() => onView(version.id)}
                >
                  {text.versions.view}
                </Button>
                <Button
                  aria-label={text.alternative.buttonName(text.versions.restore, version.name)}
                  onClick={() => setAsking({ kind: "restore", id: version.id })}
                >
                  {text.versions.restore}
                </Button>
              </div>
              {asking?.kind === "restore" && asking.id === version.id ? (
                <Confirm
                  message={text.versions.restoreConfirm}
                  confirmLabel={text.versions.confirmRestore}
                  cancelLabel={text.versions.cancel}
                  onConfirm={() => {
                    setAsking(null);
                    onRestore(version.id);
                  }}
                  onCancel={() => setAsking(null)}
                />
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
