"use client";

/** 구역 목록 아래의 "구역 비교" 버튼과 비교 대화상자 */
import { useId, useMemo, useRef, useState } from "react";
import { Button } from "@/components/button";
import { countAnalyzed, listCandidates } from "@/lib/compare/candidates";
import { compareMessages } from "@/lib/compare/messages.ko";
import { useZoneStore } from "@/lib/zone/store";
import { CompareDialog } from "./compare-dialog";

export function CompareZones() {
  const zones = useZoneStore((state) => state.zones);
  const results = useZoneStore((state) => state.results);
  const candidates = useMemo(() => listCandidates(zones, results), [zones, results]);
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const reasonId = useId();
  const enabled = countAnalyzed(candidates) >= 2;

  // 브라우저의 초점 되돌리기에 기대지 않고 직접 옮긴다.
  function close() {
    button.current?.focus();
    setOpen(false);
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1">
      <Button
        ref={button}
        disabled={!enabled}
        aria-describedby={enabled ? undefined : reasonId}
        onClick={() => setOpen(true)}
      >
        {compareMessages.button}
      </Button>
      {enabled ? null : (
        <p id={reasonId} className="m-0 text-[13px] text-ink-2">
          {compareMessages.needTwo}
        </p>
      )}
      {open ? <CompareDialog candidates={candidates} onClose={close} /> : null}
    </div>
  );
}
