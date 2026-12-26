"use client";

import { useId } from "react";
import { Button } from "@/components/button";
import { Disclosure } from "@/components/ui";
import { ServerText } from "@/components/zone/server-text";
import type { QualityStatus, QualityCheck } from "@/lib/api";
import { ITEMS_AT_FIRST, expectedText, splitItems } from "@/lib/quality/content";
import { qualityMessages as text } from "@/lib/quality/messages";

/** 접고 편 상태. 자료 묶음이 다시 나뉘어도 남도록 화면이 갖는다. */
export interface Folds {
  isOpen: (key: string, initial: boolean) => boolean;
  set: (key: string, open: boolean) => void;
}

/** 결과는 글자로 말하고, 색과 굵기는 거든다. */
const TONES: Readonly<Record<QualityStatus, string>> = {
  fail: "border-warn-ink bg-warn-soft font-semibold text-warn-ink",
  warn: "border-warn-ink/40 bg-warn-soft text-warn-ink",
  pass: "border-line bg-surface-2 text-ink-2",
};

function CheckItem({ datasetId, check, folds }: { datasetId: string; check: QualityCheck; folds: Folds }) {
  const listId = useId();
  const expected = expectedText(check.expected);
  const { listed, omitted } = splitItems(check.items);
  const key = `${datasetId}:${check.check_id}:items`;
  const all = folds.isOpen(key, false);
  const rest = listed.length - ITEMS_AT_FIRST;

  return (
    <li className="border-t border-line py-1.5 first:border-t-0">
      <p className="m-0">
        <span className={`mr-1 inline-block rounded-[3px] border px-1 ${TONES[check.status]}`}>
          {text.checks.status[check.status]}
        </span>{" "}
        <ServerText>{check.message}</ServerText>
      </p>
      {expected !== null ? (
        <p className="m-0 mt-0.5 text-ink-2">
          <ServerText>{text.checks.expected(expected)}</ServerText>
        </p>
      ) : null}
      {listed.length > 0 ? (
        <ul id={listId} className="m-0 mt-1 list-disc pl-5">
          {(all ? listed : listed.slice(0, ITEMS_AT_FIRST)).map((line, index) => (
            <li key={index} className="wrap-anywhere">
              <ServerText>{line}</ServerText>
            </li>
          ))}
        </ul>
      ) : null}
      {rest > 0 ? (
        <Button className="mt-1 print:hidden" aria-expanded={all} aria-controls={listId} onClick={() => folds.set(key, !all)}>
          {all ? text.checks.hideRest : text.checks.showRest(rest)}
        </Button>
      ) : null}
      {omitted !== null ? <p className="m-0 mt-1 text-ink-2">{text.checks.partial(omitted)}</p> : null}
    </li>
  );
}

/** `checks`는 보일 순서대로다. 통과한 검사는 접어 둔다. */
export function CheckList({ datasetId, checks, folds }: { datasetId: string; checks: readonly QualityCheck[]; folds: Folds }) {
  const headingId = useId();
  const problems = checks.filter((check) => check.status !== "pass");
  const passed = checks.filter((check) => check.status === "pass");
  const passedKey = `${datasetId}:passed`;
  const items = (list: readonly QualityCheck[]) =>
    list.map((check, index) => (
      <CheckItem key={`${check.check_id}:${index}`} datasetId={datasetId} check={check} folds={folds} />
    ));

  return (
    <div className="mt-3 text-[13px]">
      <p id={headingId} className="m-0 break-after-avoid text-[14px] font-semibold">
        {text.checks.heading}
      </p>
      {problems.length > 0 ? (
        <ul aria-labelledby={headingId} className="m-0 list-none p-0">
          {items(problems)}
        </ul>
      ) : null}
      {passed.length > 0 ? (
        <Disclosure
          id={`quality-${datasetId}-passed`}
          title={text.checks.passed(passed.length)}
          open={folds.isOpen(passedKey, false)}
          onToggle={(open) => folds.set(passedKey, open)}
        >
          <ul className="m-0 list-none p-0">{items(passed)}</ul>
        </Disclosure>
      ) : null}
    </div>
  );
}
