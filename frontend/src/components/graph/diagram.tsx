"use client";

import { useId, useState } from "react";
import { Button } from "@/components/button";
import { formatCount } from "@/lib/format";
import { writeAddress } from "@/lib/graph/address";
import type { Diagram, DiagramRow, LineKind } from "@/lib/graph/diagram";
import { graphMessages } from "@/lib/graph/messages";
import type { NodeRef } from "@/lib/graph/model";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { koreanLang, NodeName } from "./node-name";
import { KindKey, KindShape } from "./shape";

const text = graphMessages.diagram;

/** 한쪽에 처음 보이는 줄 수 */
const FIRST = 12;
/** 줄의 높이(Tailwind h-11)와 제목 칸의 높이, 가운데 항목 상자의 아래 끝(이름이 두 줄 이하일 때). 선의 위치를 이 값으로만 정한다. */
const ROW = 44;
const HEAD = 72;
const NODE_BOTTOM = 60;

type Side = "left" | "right";
type Active = { side: Side; id: string } | null;

interface Columns {
  heading: (count: string) => string;
  empty: string;
}

interface RelationDiagramProps {
  diagram: Diagram;
  center: NodeRef;
  left: Columns;
  right: Columns;
}

const rowY = (at: number): number => HEAD + at * ROW + ROW / 2;

const LINE_STYLES: Readonly<Record<LineKind, { width: number; dash?: string }>> = {
  text: { width: 1.5 },
  shared: { width: 3.5 },
  near: { width: 1.5, dash: "5 4" },
};

/** 선 하나. 가로 좌표는 0–100(폭에 맞춰 늘어난다), 세로는 px이다. */
function Line({ d, kind, faint, dimmed }: { d: string; kind: LineKind; faint?: boolean; dimmed: boolean }) {
  const style = LINE_STYLES[kind];
  return (
    <path
      d={d}
      fill="none"
      vectorEffect="non-scaling-stroke"
      strokeWidth={faint ? 1 : style.width}
      strokeDasharray={faint ? undefined : style.dash}
      className={`${faint ? "stroke-line" : "stroke-ink-2"} ${dimmed ? "opacity-20" : ""}`}
    />
  );
}

interface ColumnProps {
  side: Side;
  columns: Columns;
  rows: readonly DiagramRow[];
  visible: readonly DiagramRow[];
  expanded: boolean;
  onToggle: () => void;
  dimmed: (side: Side, id: string) => boolean;
  onActive: (active: Active) => void;
}

/** 줄의 글: 이름, 그 아래에 원래 한국어 이름(영어 화면)과 값. 줄 높이가 정해져 있어 두 줄을 넘기지 않는다. */
function RowText({ node, measure }: { node: NodeRef; measure: string | null }) {
  const language = useLanguage();
  const original = language === "en" ? node.nameKo : undefined;
  return (
    <span className="min-w-0 flex-1 leading-tight">
      <span className="block truncate">{mixedText(node.name, language)}</span>{" "}
      {original === undefined && measure === null ? null : (
        <span className="block truncate text-[13px] text-ink-2 tabular-nums">
          {original === undefined ? null : <span lang="ko">{original}</span>}
          {original !== undefined && measure !== null ? " · " : null}
          {measure === null ? null : mixedText(measure, language)}
        </span>
      )}
    </span>
  );
}

function Column({ side, columns, rows, visible, expanded, onToggle, dimmed, onActive }: ColumnProps) {
  const language = useLanguage();
  const headingId = useId();
  const listId = useId();
  return (
    <div className={`min-w-0 ${side === "left" ? "md:col-start-1" : "md:col-start-3"} md:row-start-1`}>
      <h4 id={headingId} className="m-0 flex items-end pb-1 text-[14px] font-semibold md:h-[72px]">
        {columns.heading(formatCount(rows.length))}
      </h4>
      {rows.length === 0 ? (
        <p className="m-0 py-2 text-ink-2">{columns.empty}</p>
      ) : (
        <ul id={listId} aria-labelledby={headingId} className="m-0 list-none p-0">
          {visible.map((row) => (
            <li
              key={row.node.id}
              className={`h-11 ${dimmed(side, row.node.id) ? "opacity-40" : ""}`}
              onMouseEnter={() => onActive({ side, id: row.node.id })}
              onMouseLeave={() => onActive(null)}
            >
              <a
                href={writeAddress(row.node.id)}
                title={row.node.name}
                lang={koreanLang(row.node.name, language)}
                onFocus={() => onActive({ side, id: row.node.id })}
                onBlur={() => onActive(null)}
                className="flex h-full min-w-0 items-center gap-2 border-b border-line px-1 text-ink hover:bg-surface-2"
              >
                <KindShape kind={row.node.kind} />
                <RowText node={row.node} measure={row.measure} />
              </a>
            </li>
          ))}
        </ul>
      )}
      {rows.length > FIRST ? (
        <Button className="mt-2" aria-expanded={expanded} aria-controls={listId} onClick={onToggle}>
          {expanded ? text.less(formatCount(FIRST)) : text.more(formatCount(rows.length - FIRST))}
        </Button>
      ) : null}
    </div>
  );
}

/** 그림 아래의 범례. 지금 그린 선만 적으며, 선의 뜻은 선을 그리는 폭(768px 이상)에서만 보인다. */
function Legend({ rows, faint, containment }: { rows: readonly DiagramRow[]; faint: boolean; containment: boolean }) {
  const lines = rows.map((row) => row.line);
  const items: [LineKind | "faint", string][] = [];
  if (lines.includes("text")) items.push(["text", text.legendText]);
  if (lines.includes("shared")) items.push(["shared", text.legendOverlap]);
  if (lines.includes("near")) items.push(["near", text.legendNear]);
  if (faint) items.push(["faint", text.legendFaint]);
  return (
    <div className="mt-3 border-t border-line pt-2 text-[13px] text-ink-2">
      <KindKey />
      {items.length > 0 ? (
        <ul aria-label={text.legend} className="m-0 mt-1 hidden list-none flex-wrap gap-x-4 p-0 md:flex">
          {items.map(([kind, label]) => (
            <li key={kind} className="inline-flex items-center gap-1.5">
              <svg aria-hidden="true" viewBox="0 0 28 8" className="h-2 w-7 shrink-0">
                <path
                  d="M1 4h26"
                  fill="none"
                  strokeWidth={kind === "faint" ? 1 : LINE_STYLES[kind].width}
                  strokeDasharray={kind === "faint" ? undefined : LINE_STYLES[kind].dash}
                  className={kind === "faint" ? "stroke-line" : "stroke-ink-2"}
                />
              </svg>
              {label}
            </li>
          ))}
        </ul>
      ) : null}
      {containment ? <p className="m-0 mt-1">{text.legendInside}</p> : null}
    </div>
  );
}

/**
 * 가운데 고른 항목, 왼쪽 이름, 오른쪽 유산. 두 목록은 진짜 `ul`과 링크이고 선만 SVG(장식)로 그린다.
 * 768px보다 좁으면 선을 빼고 두 목록을 위아래로 쌓는다.
 */
export function RelationDiagram({ diagram, center, left, right }: RelationDiagramProps) {
  const language = useLanguage();
  const [open, setOpen] = useState<Readonly<Record<Side, boolean>>>({ left: false, right: false });
  const [active, setActive] = useState<Active>(null);
  const visible = {
    left: open.left ? diagram.left : diagram.left.slice(0, FIRST),
    right: open.right ? diagram.right : diagram.right.slice(0, FIRST),
  };
  const at = {
    left: new Map(visible.left.map((row, index) => [row.node.id, index])),
    right: new Map(visible.right.map((row, index) => [row.node.id, index])),
  };
  const faint = diagram.faint.filter((link) => at.left.has(link.name) && at.right.has(link.heritage));

  /** 올리거나 초점이 간 줄과 옅은 선으로 이어진 상대 줄 */
  const linked = new Set(
    active === null
      ? []
      : faint
          .filter((link) => (active.side === "left" ? link.name : link.heritage) === active.id)
          .map((link) => (active.side === "left" ? link.heritage : link.name)),
  );
  const dimmed = (side: Side, id: string): boolean =>
    active !== null && !(active.side === side && active.id === id) && !(active.side !== side && linked.has(id));
  const height = HEAD + Math.max(visible.left.length, visible.right.length) * ROW;

  const column = (side: Side) => (
    <Column
      side={side}
      columns={side === "left" ? left : right}
      rows={diagram[side]}
      visible={visible[side]}
      expanded={open[side]}
      onToggle={() => setOpen((current) => ({ ...current, [side]: !current[side] }))}
      dimmed={dimmed}
      onActive={setActive}
    />
  );

  return (
    <>
      <div className="mt-2 flex flex-col gap-3 md:grid md:grid-cols-[minmax(0,1fr)_minmax(5rem,9rem)_minmax(0,1.6fr)] md:gap-0">
        {column("left")}
        <div className="relative hidden md:col-start-2 md:row-start-1 md:block" aria-hidden="true">
          <svg viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" className="absolute inset-x-0 top-0 w-full" style={{ height }}>
            {faint.map((link) => {
              const from = rowY(at.left.get(link.name)!);
              const to = rowY(at.right.get(link.heritage)!);
              const lit = active !== null && (active.side === "left" ? link.name : link.heritage) === active.id;
              return (
                <Line
                  key={`${link.name} ${link.heritage}`}
                  d={`M0 ${from}C50 ${from} 50 ${to} 100 ${to}`}
                  kind="text"
                  faint={!lit}
                  dimmed={active !== null && !lit}
                />
              );
            })}
            {(["left", "right"] as const).flatMap((side) =>
              visible[side].map((row, index) => {
                const y = rowY(index);
                const end = side === "left" ? 0 : 100;
                return (
                  <Line
                    key={`${side} ${row.node.id}`}
                    d={`M50 ${NODE_BOTTOM}Q50 ${y} ${end} ${y}`}
                    kind={row.line}
                    dimmed={active !== null && !(active.side === side && active.id === row.node.id)}
                  />
                );
              }),
            )}
          </svg>
          {/* 긴 이름은 자르지 않고 상자를 아래로 늘린다. 늘어난 만큼 선의 첫 부분이 상자에 가려진다. */}
          <p
            title={center.name}
            lang={koreanLang(center.name, language)}
            className="absolute inset-x-1 top-1 m-0 flex min-h-14 items-center justify-center gap-1.5 rounded-[3px] border-2 border-ink bg-surface px-1 py-0.5 text-center font-semibold leading-tight"
          >
            <KindShape kind={center.kind} />
            <NodeName node={center} className="min-w-0 wrap-anywhere" />
          </p>
        </div>
        {column("right")}
      </div>
      <Legend rows={[...visible.left, ...visible.right]} faint={faint.length > 0} containment={diagram.hasContainment} />
    </>
  );
}
