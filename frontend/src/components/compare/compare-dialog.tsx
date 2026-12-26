"use client";

/** 구역 비교 대화상자: 비교할 구역 고르기와 비교표. 열 때마다 새로 만든다. */
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Button } from "@/components/button";
import {
  MAX_COMPARED,
  defaultSelection,
  selectedCandidates,
  toggleSelection,
  type Candidate,
} from "@/lib/compare/candidates";
import { buildComparison } from "@/lib/compare/content";
import { compareMessages } from "@/lib/compare/messages";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { ComparisonView } from "./comparison-view";

const messages = compareMessages.picker;

const UNAVAILABLE_REASONS = {
  "not-analyzed": "notAnalyzed",
  stale: "stale",
  "other-analysis": "otherAnalysis",
} as const;

function ZoneChoice({
  candidate,
  checked,
  full,
  onToggle,
}: {
  candidate: Candidate;
  checked: boolean;
  full: boolean;
  onToggle: () => void;
}) {
  const language = useLanguage();
  const reasonId = useId();
  const reason =
    candidate.state !== "ready"
      ? messages[UNAVAILABLE_REASONS[candidate.state]]
      : full && !checked
        ? messages.full(MAX_COMPARED)
        : null;
  return (
    <li className="min-w-0">
      <label className="flex min-h-8 cursor-pointer items-start gap-2 py-1.5 has-[:disabled]:cursor-not-allowed">
        <input
          type="checkbox"
          checked={checked}
          disabled={reason !== null}
          aria-describedby={reason ? reasonId : undefined}
          onChange={onToggle}
          className="mt-0.5 size-4 shrink-0 accent-accent"
        />
        <span className="min-w-0 wrap-anywhere">{mixedText(candidate.label, language)}</span>
      </label>
      {reason ? (
        <p id={reasonId} className="-mt-1 mb-0 pl-6 text-[13px] text-ink-2">
          {reason}
        </p>
      ) : null}
    </li>
  );
}

export function CompareDialog({ candidates, onClose }: { candidates: readonly Candidate[]; onClose: () => void }) {
  useLanguage();
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const titleId = useId();
  // 처음 고른 값만 여기서 정한다. 실제로 고른 것은 그릴 때마다 지금 고를 수 있는 것과 겹쳐 본다.
  const [chosen, setChosen] = useState<readonly string[]>(() => defaultSelection(candidates));

  useEffect(() => {
    const node = dialog.current;
    // 개발 모드에서 효과가 두 번 실행돼도 열린 대화상자를 다시 열지 않는다.
    if (node && !node.open) node.showModal();
    heading.current?.focus();
  }, []);

  const selected = selectedCandidates(candidates, chosen);
  const entries = selected.flatMap(({ input }) => (input ? [input] : []));
  const comparison = entries.length >= 2 ? buildComparison(entries) : null;
  const shortage = entries.length === 1 ? compareMessages.oneMore : compareMessages.pickTwo;

  // 구역 패널이 화면 폭에 따라 숨을 수 있어 문서의 맨 위에 둔다.
  return createPortal(
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onClose={onClose}
      // 지도 화면은 Esc로 패널을 닫는다. 여기서 멈춰, 브라우저가 대화상자만 닫게 한다(preventDefault는 하지 않는다).
      onKeyDown={(event) => {
        if (event.key === "Escape") event.stopPropagation();
      }}
      className="m-auto max-h-[calc(100dvh-1rem)] w-[calc(100%-1rem)] max-w-[60rem] overflow-y-auto rounded-[3px] border border-line bg-surface p-0 text-ink shadow-lg backdrop:bg-ink/40"
    >
      <div className="sticky top-0 z-20 flex h-12 items-center justify-between gap-2 border-b border-line bg-surface px-3">
        <h2 id={titleId} ref={heading} tabIndex={-1} className="m-0 text-[15px] font-semibold">
          {compareMessages.title}
        </h2>
        <Button onClick={() => dialog.current?.close()}>{compareMessages.close}</Button>
      </div>
      <div className="px-3 pb-3 pt-2">
        <fieldset className="m-0 min-w-0 border-0 p-0">
          <legend className="mb-1 p-0 text-[14px] font-semibold">{messages.legend(MAX_COMPARED)}</legend>
          <ul className="m-0 grid list-none gap-x-4 gap-y-1 p-0 sm:grid-cols-2 lg:grid-cols-3">
            {candidates.map((candidate) => (
              <ZoneChoice
                key={candidate.id}
                candidate={candidate}
                checked={selected.includes(candidate)}
                full={selected.length >= MAX_COMPARED}
                onToggle={() => setChosen(toggleSelection(candidates, chosen, candidate.id))}
              />
            ))}
          </ul>
        </fieldset>
        <p role="status" className={comparison ? "sr-only" : "m-0 mt-3 font-medium"}>
          {comparison ? "" : shortage}
        </p>
        {comparison ? <ComparisonView comparison={comparison} /> : null}
      </div>
    </dialog>,
    document.body,
  );
}
