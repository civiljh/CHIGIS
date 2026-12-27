"use client";

/**
 * "파일에서 가져오기": 파일은 이 브라우저에서만 읽는다. 면의 목록을 먼저 보이고, 고른 것만 구역으로 더한다.
 * 파일 이름, 구역 이름, 좌표는 주소와 콘솔에 남기지 않는다.
 */
import { useId, useRef, type ChangeEvent } from "react";
import { Button } from "@/components/button";
import { Disclosure, Notice } from "@/components/ui";
import type { Bounds } from "@/lib/api";
import { formatArea } from "@/lib/format";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { useMapStore } from "@/lib/store";
import { boundsOf } from "@/lib/zone/geometry";
import { readZoneFile, type Candidate, type FileProblem, type ReadOutcome, type SkippedCounts } from "@/lib/zone/geojson/read";
import { zoneMessages } from "@/lib/zone/messages";
import { MAX_ZONES } from "@/lib/zone/record";
import { useZoneStore, type ImportView } from "@/lib/zone/store";

const messages = zoneMessages.importing;

type Loaded = Extract<ReadOutcome, { ok: true }>;

/** 늦게 끝난 앞의 읽기가 뒤에 고른 파일을 덮지 않게 한다. 화면을 옮겨도 이어 센다. */
let latestRead = 0;

/** 고른 것 가운데 쓸 수 있는 것을 앞에서부터 남은 자리만큼 */
function selectionOf(candidates: readonly Candidate[], checked: ReadonlySet<number> | null, room: number): Set<number> {
  const orders = candidates
    .filter((candidate) => candidate.problem === null && (checked === null || checked.has(candidate.order)))
    .map((candidate) => candidate.order);
  return new Set(orders.slice(0, Math.max(0, room)));
}

function skippedSentence({ points, lines, others }: SkippedCounts): string | null {
  const parts = [
    points > 0 ? messages.skippedPoints(points) : null,
    lines > 0 ? messages.skippedLines(lines) : null,
    others > 0 ? messages.skippedOthers(others) : null,
  ].filter((part) => part !== null);
  return parts.length > 0 ? messages.skipped(parts.join(", ")) : null;
}

function errorSentences(problem: FileProblem): string[] {
  if (problem.kind === "crs") {
    return [problem.name === null ? messages.errors.unknownCrs : messages.errors.crs(problem.name)];
  }
  if (problem.kind === "noPolygon") {
    const skipped = skippedSentence(problem.skipped);
    return skipped === null ? [messages.errors.noGeometry] : [messages.errors.noPolygon, skipped];
  }
  return [messages.errors[problem.kind]];
}

interface RowProps {
  candidate: Candidate;
  checked: boolean;
  disabled: boolean;
  onToggle: () => void;
}

function CandidateRow({ candidate, checked, disabled, onToggle }: RowProps) {
  const language = useLanguage();
  const id = useId();
  const detail = "block text-[13px] text-ink-2";
  return (
    <li className="border-t border-line first:border-t-0">
      <label className={`flex min-h-8 items-start gap-2 px-2 py-1 ${disabled ? "" : "cursor-pointer"}`}>
        <input
          type="checkbox"
          checked={checked}
          disabled={disabled}
          onChange={onToggle}
          aria-labelledby={`${id}-name`}
          aria-describedby={`${id}-detail`}
          className="mt-1 size-4 shrink-0"
        />
        <span className="min-w-0 flex-1 break-words">
          <span id={`${id}-name`} className="block font-medium">
            {candidate.name === null ? messages.unnamed(candidate.order) : mixedText(candidate.name, language)}
          </span>
          <span id={`${id}-detail`} className="block">
            {candidate.areaM2 !== null ? (
              <span className={detail}>{messages.approxArea(formatArea(candidate.areaM2))}</span>
            ) : null}
            {candidate.problem === null ? (
              <>
                <span className={detail}>{messages.usable}</span>
                {candidate.form ? <span className={detail}>{messages.conditionsKept}</span> : null}
                {candidate.formDropped ? <span className={detail}>{messages.conditionsDropped}</span> : null}
              </>
            ) : (
              <span className="block text-[13px] text-warn-ink">
                {messages.unusable(messages.problems[candidate.problem])}
              </span>
            )}
          </span>
        </span>
      </label>
    </li>
  );
}

interface ListProps {
  loaded: Loaded;
  selected: ReadonlySet<number>;
  room: number;
  onToggle: (order: number) => void;
  onAdd: () => void;
  onCancel: () => void;
}

function CandidateList({ loaded, selected, room, onToggle, onAdd, onCancel }: ListProps) {
  const { candidates, total, skipped } = loaded;
  const usable = candidates.some((candidate) => candidate.problem === null);
  const skippedText = skippedSentence(skipped);
  return (
    <div className="mt-2">
      {total > candidates.length ? <p className="m-0 text-[13px]">{messages.truncated(candidates.length)}</p> : null}
      {skippedText ? <p className="m-0 text-[13px] text-ink-2">{skippedText}</p> : null}
      <p className="m-0 text-[13px]">{messages.room(room, selected.size)}</p>
      {room <= 0 ? <p className="m-0 text-[13px] text-warn-ink">{messages.noRoom}</p> : null}
      {usable ? null : <p className="m-0 text-[13px] text-warn-ink">{messages.noneUsable}</p>}
      {/* 쓸 수 있는 것이 없으면 안의 칸이 모두 꺼져 있어, 목록이 초점을 받아야 키보드로 스크롤할 수 있다. */}
      <ul
        aria-label={messages.listLabel}
        tabIndex={usable ? undefined : 0}
        className="relative m-0 my-2 max-h-80 list-none overflow-y-auto rounded-[3px] border border-line p-0"
      >
        {candidates.map((candidate) => {
          const checked = selected.has(candidate.order);
          return (
            <CandidateRow
              key={candidate.order}
              candidate={candidate}
              checked={checked}
              disabled={candidate.problem !== null || (!checked && selected.size >= room)}
              onToggle={() => onToggle(candidate.order)}
            />
          );
        })}
      </ul>
      <div className="flex flex-wrap gap-1">
        <Button variant="primary" disabled={selected.size === 0} onClick={onAdd}>
          {messages.add}
        </Button>
        <Button onClick={onCancel}>{messages.cancel}</Button>
      </div>
    </div>
  );
}

export function ZoneImport({ bounds, onImported }: { bounds: Bounds; onImported: () => void }) {
  // 다른 화면에 다녀와도 고르던 목록이 남는다.
  const open = useZoneStore((state) => state.importOpen);
  const view = useZoneStore((state) => state.importView);
  const keepInput = useZoneStore((state) => state.keepInput);
  const setView = (importView: ImportView) => keepInput({ importView });
  const room = useZoneStore((state) => MAX_ZONES - state.zones.length);
  const addZones = useZoneStore((state) => state.addZones);
  const input = useRef<HTMLInputElement>(null);
  const chooseButton = useRef<HTMLButtonElement>(null);

  async function pick(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    // 고친 파일을 같은 이름으로 다시 골라도 알 수 있게 비운다.
    event.target.value = "";
    if (!file) return;
    const token = ++latestRead;
    setView({ kind: "reading" });
    const outcome = await readZoneFile(file, bounds);
    if (token !== latestRead) return;
    if (!outcome.ok) setView({ kind: "error", problem: outcome.problem });
    else setView({ kind: "list", loaded: outcome, checked: selectionOf(outcome.candidates, null, room) });
  }

  const selected = view.kind === "list" ? selectionOf(view.loaded.candidates, view.checked, room) : new Set<number>();

  function toggle(order: number) {
    if (view.kind !== "list") return;
    const checked = new Set(selected);
    if (!checked.delete(order)) checked.add(order);
    setView({ ...view, checked });
  }

  function add(loaded: Loaded) {
    const items = loaded.candidates.flatMap((candidate) =>
      candidate.problem === null && selected.has(candidate.order)
        ? [{ name: candidate.name, geometry: candidate.geometry, form: candidate.form }]
        : [],
    );
    const added = addZones(items).length;
    if (added === 0) return;
    // "지도에서 보기"와 달리 좁은 화면에서도 패널을 닫지 않는다. 바로 조건을 넣고 분석할 수 있어야 한다.
    useMapStore.getState().requestBounds(boundsOf(items[0]!.geometry));
    setView({ kind: "added", count: added });
    onImported();
  }

  function cancel() {
    setView({ kind: "idle" });
    chooseButton.current?.focus();
  }

  const status =
    view.kind === "reading"
      ? messages.reading
      : view.kind === "list"
        ? messages.found(view.loaded.total)
        : view.kind === "added"
          ? messages.added(view.count)
          : "";

  return (
    <Disclosure id="zone-import" title={messages.title} open={open} onToggle={(importOpen) => keepInput({ importOpen })}>
      <p className="m-0 mb-2 text-[13px] text-ink-2">{messages.hint}</p>
      <Button ref={chooseButton} disabled={view.kind === "reading"} onClick={() => input.current?.click()}>
        {messages.choose}
      </Button>
      {/* 파일 고르기 창은 위의 버튼이 연다. 숨은 입력은 자리를 차지하지 않는다. */}
      <input ref={input} type="file" accept=".geojson,.json" hidden onChange={(event) => void pick(event)} />
      <p role="status" className={status ? "m-0 mt-2" : "sr-only"}>
        {status}
      </p>
      {view.kind === "error" ? (
        <div role="alert" className="mt-2">
          <Notice tone="warn">
            {errorSentences(view.problem).map((sentence) => (
              <p key={sentence} className="m-0">
                {sentence}
              </p>
            ))}
          </Notice>
        </div>
      ) : null}
      {view.kind === "list" ? (
        <CandidateList
          loaded={view.loaded}
          selected={selected}
          room={room}
          onToggle={toggle}
          onAdd={() => add(view.loaded)}
          onCancel={cancel}
        />
      ) : null}
    </Disclosure>
  );
}
