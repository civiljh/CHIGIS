"use client";

/**
 * 고치는 도엽의 기준점 목록. 지도에서 고르고 끄는 일을 키보드로도 할 수 있게 여기에 모두 둔다.
 * 200줄이 넘을 수 있어 자기 상자 안에서 스크롤한다. 줄마다 단추가 여럿이라 Tab은 한 줄의 단추에만 멈추고
 * (마지막으로 초점이 있던 줄, 없으면 고른 줄, 없으면 첫 줄) 줄은 위·아래 방향키(Home, End)로 옮긴다.
 */
import { Fragment, useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type Ref } from "react";
import type { LonLatPair } from "@/lib/api/georef";
import type { EditPoint, SheetEdit } from "@/lib/georef/edit";
import { meters, round7 } from "@/lib/georef/format";
import { georefMessages as text } from "@/lib/georef/messages";
import { MAX_BOUNDS } from "@/lib/map/config";

interface PointTableProps {
  edit: SheetEdit;
  /** 지도의 화살표와 같은 어긋남(m). 모르면 null */
  offsetOf: (point: EditPoint) => number | null;
  offsetLabel: string;
  selected: string | null;
  onToggle: (key: string) => void;
  onShow: (key: string) => void;
  onMove: (key: string, target: LonLatPair) => void;
  onRemove: (key: string) => void;
}

const SMALL =
  "min-h-7 cursor-pointer whitespace-nowrap rounded-[3px] border border-line bg-surface px-1 text-[12px] leading-tight hover:bg-surface-2";

function Small({ label, name, onClick, expanded, tabbable }: {
  label: string;
  name: string;
  onClick: () => void;
  expanded?: boolean;
  tabbable: boolean;
}) {
  return (
    <button
      type="button"
      aria-label={name}
      aria-expanded={expanded}
      tabIndex={tabbable ? 0 : -1}
      onClick={onClick}
      className={SMALL}
    >
      {label}
    </button>
  );
}

/** 목록의 단추에서 방향키를 누르면 다른 줄의 같은 자리 단추로 간다. 위치 고치기의 입력은 건드리지 않는다. */
function moveRow(event: KeyboardEvent<HTMLTableSectionElement>): void {
  const button = event.target;
  if (!(button instanceof HTMLButtonElement)) return;
  const row = button.closest("tr[data-key]");
  if (!row) return;
  const rows = Array.from(event.currentTarget.querySelectorAll("tr[data-key]"));
  const at = rows.indexOf(row);
  const targets: Readonly<Record<string, number>> = { ArrowUp: at - 1, ArrowDown: at + 1, Home: 0, End: rows.length - 1 };
  const to = targets[event.key];
  if (to === undefined) return;
  event.preventDefault();
  const column = Array.from(row.querySelectorAll("button")).indexOf(button);
  const buttons = rows[to]?.querySelectorAll("button");
  buttons?.[Math.min(column, buttons.length - 1)]?.focus();
}

function stateOf(point: EditPoint): string {
  if (point.enabled) return text.edit.used;
  return point.reason ? text.edit.auto(text.edit.reasons[point.reason]) : text.edit.off;
}

function rowOf(box: HTMLElement | null, key: string): HTMLElement | null {
  return Array.from(box?.querySelectorAll<HTMLElement>("tr[data-key]") ?? []).find((row) => row.dataset["key"] === key) ?? null;
}

/** 지도 안의 숫자인가 */
function parsed(lon: string, lat: string): LonLatPair | null {
  const [x, y] = [Number(lon.trim()), Number(lat.trim())];
  const [[west, south], [east, north]] = MAX_BOUNDS;
  if (!lon.trim() || !lat.trim() || !Number.isFinite(x) || !Number.isFinite(y)) return null;
  return x >= west && x <= east && y >= south && y <= north ? round7([x, y]) : null;
}

function Field({ label, value, onChange, invalid, errorId, ref }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  invalid: boolean;
  errorId: string;
  ref?: Ref<HTMLInputElement>;
}) {
  return (
    <label className="flex min-w-0 flex-1 basis-28 items-center gap-1">
      <span className="shrink-0 text-ink-2">{label}</span>
      <input
        ref={ref}
        type="text"
        inputMode="decimal"
        value={value}
        aria-invalid={invalid}
        aria-describedby={invalid ? errorId : undefined}
        onChange={(event) => onChange(event.target.value)}
        className="h-7 w-full min-w-0 rounded-[3px] border border-line bg-surface px-1.5 tabular-nums"
      />
    </label>
  );
}

/** 경도와 위도를 적어 점을 옮긴다. */
function PositionForm({ point, onApply, onCancel }: {
  point: EditPoint;
  onApply: (target: LonLatPair) => void;
  onCancel: () => void;
}) {
  const [lon, setLon] = useState(() => point.target[0].toFixed(7));
  const [lat, setLat] = useState(() => point.target[1].toFixed(7));
  const [bad, setBad] = useState(false);
  const errorId = useId();
  const firstRef = useRef<HTMLInputElement>(null);

  useEffect(() => firstRef.current?.focus(), []);

  const submit = (event: FormEvent): void => {
    event.preventDefault();
    const target = parsed(lon, lat);
    if (target) onApply(target);
    else setBad(true);
  };
  /** 고치면 잘못 알림을 지운다. */
  const change = (set: (value: string) => void) => (value: string): void => {
    set(value);
    setBad(false);
  };
  return (
    <form
      onSubmit={submit}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.stopPropagation();
          onCancel();
        }
      }}
      className="flex flex-wrap items-center gap-2 py-1 text-[12px]"
    >
      <Field label={text.edit.lon} value={lon} onChange={change(setLon)} invalid={bad} errorId={errorId} ref={firstRef} />
      <Field label={text.edit.lat} value={lat} onChange={change(setLat)} invalid={bad} errorId={errorId} />
      <button type="submit" className={SMALL}>
        {text.edit.apply}
      </button>
      <button type="button" className={SMALL} onClick={onCancel}>
        {text.edit.cancel}
      </button>
      {bad ? (
        <p id={errorId} role="alert" className="m-0 w-full text-warn-ink">
          {text.edit.badPosition}
        </p>
      ) : null}
    </form>
  );
}

export function PointTable({ edit, offsetOf, offsetLabel, selected, onToggle, onShow, onMove, onRemove }: PointTableProps) {
  const [editing, setEditing] = useState<string | null>(null);
  /** 마지막으로 초점이 있던 줄. 지도에서 다른 점을 고르면 잊는다. */
  const [focused, setFocused] = useState<string | null>(null);
  const [seen, setSeen] = useState(selected);
  if (seen !== selected) {
    setSeen(selected);
    setFocused(null);
  }
  const listed = (key: string | null): key is string => key !== null && edit.points.some((point) => point.key === key);
  /** Tab으로 갈 수 있는 줄 */
  const reachable = listed(focused) ? focused : listed(selected) ? selected : edit.points[0]?.key;
  const hintId = useId();
  const boxRef = useRef<HTMLDivElement>(null);
  /** "위치 고치기"를 끝낸 뒤 초점을 돌려줄 줄 */
  const returnTo = useRef<string | null>(null);

  // 지도에서 고른 줄이 목록 상자 안에 보이게 한다. 화면 전체는 스크롤하지 않는다.
  useEffect(() => {
    const box = boxRef.current;
    const row = selected === null ? null : rowOf(box, selected);
    if (!box || !row) return;
    const head = box.querySelector("thead")?.offsetHeight ?? 0;
    if (row.offsetTop - head < box.scrollTop) box.scrollTop = row.offsetTop - head;
    else if (row.offsetTop + row.offsetHeight > box.scrollTop + box.clientHeight) {
      box.scrollTop = row.offsetTop + row.offsetHeight - box.clientHeight;
    }
  }, [selected]);

  useEffect(() => {
    if (editing !== null || returnTo.current === null) return;
    rowOf(boxRef.current, returnTo.current)?.querySelector<HTMLButtonElement>("button[aria-expanded]")?.focus();
    returnTo.current = null;
  });

  const close = (key: string): void => {
    returnTo.current = key;
    setEditing(null);
  };

  return (
    <>
      <p id={hintId} className="m-0 mb-1 text-[12px] text-ink-2">
        {text.edit.tableKeys}
      </p>
      <div ref={boxRef} tabIndex={-1} className="relative max-h-80 scroll-pt-8 overflow-y-auto rounded-[3px] border border-line">
        <table aria-describedby={hintId} className="w-full border-collapse text-[12px] sm:text-[13px]">
          <caption className="sr-only">{text.edit.table}</caption>
          <thead className="sticky top-0 bg-surface-2">
            <tr className="text-left">
              <th scope="col" className="w-8 px-1 py-1 font-medium">
                {text.edit.number}
              </th>
              <th scope="col" className="px-1 py-1 font-medium">
                {text.edit.state}
              </th>
              <th scope="col" className="px-1 py-1 text-right font-medium">
                {offsetLabel}
              </th>
              <th scope="col" className="px-1 py-1 font-medium">
                {text.edit.actions}
              </th>
            </tr>
          </thead>
          <tbody onKeyDown={moveRow}>
            {edit.points.map((point) => {
              const chosen = point.key === selected;
              const offset = offsetOf(point);
              const tags = [point.added ? text.edit.added : null, point.moved ? text.edit.moved : null].filter(Boolean);
              return (
                <Fragment key={point.key}>
                  <tr
                    data-key={point.key}
                    onFocus={() => setFocused(point.key)}
                    aria-current={chosen ? "true" : undefined}
                    className={`border-t border-line ${chosen ? "bg-accent-soft" : ""}`}
                  >
                    <th scope="row" className="px-1 py-1 text-left font-normal tabular-nums">
                      {point.number}
                    </th>
                    <td className={`px-1 py-1 ${point.enabled ? "" : "text-ink-2"}`}>
                      {stateOf(point)}
                      {tags.map((tag) => (
                        <span key={tag} className="ml-1 inline-block rounded-[3px] border border-accent px-1 text-accent">
                          {tag}
                        </span>
                      ))}
                    </td>
                    <td className="px-1 py-1 text-right tabular-nums">{offset === null ? "—" : meters(offset)}</td>
                    <td className="px-1 py-1">
                      <div className="flex flex-wrap gap-1">
                        <Small
                          label={point.enabled ? text.edit.disable : text.edit.enable}
                          name={point.enabled ? text.edit.disableName(point.number) : text.edit.enableName(point.number)}
                          onClick={() => onToggle(point.key)}
                          tabbable={point.key === reachable}
                        />
                        <Small
                          label={text.edit.show}
                          name={text.edit.showName(point.number)}
                          onClick={() => onShow(point.key)}
                          tabbable={point.key === reachable}
                        />
                        <Small
                          label={text.edit.position}
                          name={text.edit.positionName(point.number)}
                          expanded={editing === point.key}
                          onClick={() => setEditing(editing === point.key ? null : point.key)}
                          tabbable={point.key === reachable}
                        />
                        {point.added ? (
                          <Small
                            label={text.edit.remove}
                            name={text.edit.removeName(point.number)}
                            onClick={() => {
                              onRemove(point.key);
                              boxRef.current?.focus();
                            }}
                            tabbable={point.key === reachable}
                          />
                        ) : null}
                      </div>
                    </td>
                  </tr>
                  {editing === point.key ? (
                    <tr className={chosen ? "bg-accent-soft" : ""}>
                      <td colSpan={4} className="px-1">
                        <PositionForm
                          point={point}
                          onApply={(target) => {
                            onMove(point.key, target);
                            close(point.key);
                          }}
                          onCancel={() => close(point.key)}
                        />
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}
