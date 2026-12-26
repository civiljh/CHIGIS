"use client";

import { useId, useMemo, useState, type FormEvent } from "react";
import { Button } from "@/components/button";
import { DOCKED_QUERY, useMediaQuery } from "@/hooks/use-media-query";
import { formatCount } from "@/lib/format";
import { writeAddress } from "@/lib/graph/address";
import { graphMessages } from "@/lib/graph/messages";
import { allNodes, type GraphIndex } from "@/lib/graph/model";
import { searchNodes, type SearchKind } from "@/lib/graph/search";
import { useLanguage } from "@/lib/i18n/language";
import { koreanLang, NodeName } from "./node-name";
import { KINDS, KindKey, KindShape } from "./shape";

const text = graphMessages.finder;
const LIMIT = 50;
const FIELD = "h-8 min-w-0 rounded-[3px] border border-line bg-surface px-2 text-[14px]";

/** 1024px부터는 왼쪽에 붙어 있고, 그보다 좁으면 위에 두고 하나를 고르면 접는다. */
export function Finder({ index, selectedId }: { index: GraphIndex; selectedId: string | null }) {
  const language = useLanguage();
  const headingId = useId();
  const bodyId = useId();
  const wide = useMediaQuery(DOCKED_QUERY, true);
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<SearchKind>("all");
  // 펼친 것은 그때 고른 항목에만 적용한다. 다른 항목을 고르면 다시 접힌다.
  const [openedFor, setOpenedFor] = useState<string | null>(null);
  const nodes = useMemo(() => allNodes(index), [index]);
  const found = useMemo(() => searchNodes(nodes, query, kind), [nodes, query, kind]);
  const collapsible = !wide && selectedId !== null;
  const open = !collapsible || openedFor === selectedId;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const first = found[0];
    if (query.trim() !== "" && first) window.location.hash = writeAddress(first.id);
  };

  const shown = found.slice(0, LIMIT);
  const status =
    found.length === 0
      ? text.none
      : found.length > LIMIT
        ? text.capped(formatCount(found.length), formatCount(LIMIT))
        : text.count(formatCount(found.length));

  return (
    <section
      aria-labelledby={headingId}
      className="rounded-[3px] border border-line bg-surface p-3 lg:sticky lg:top-3 lg:flex lg:max-h-[calc(100vh-1.5rem)] lg:flex-col"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id={headingId} className="m-0 text-[15px] font-semibold">
          {text.heading}
        </h2>
        {collapsible ? (
          <Button aria-expanded={open} aria-controls={bodyId} onClick={() => setOpenedFor(open ? null : selectedId)}>
            {open ? text.close : text.open}
          </Button>
        ) : null}
      </div>
      <div id={bodyId} hidden={!open} className="mt-2 lg:flex lg:min-h-0 lg:flex-1 lg:flex-col">
        <form role="search" onSubmit={submit} className="flex gap-2">
          <label className="flex min-w-0 flex-1 flex-col text-[13px] text-ink-2">
            {text.query}
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={text.placeholder}
              autoComplete="off"
              className={`${FIELD} w-full text-ink`}
            />
          </label>
          <label className="flex flex-col text-[13px] text-ink-2">
            {text.kind}
            <select value={kind} onChange={(event) => setKind(event.target.value as SearchKind)} className={`${FIELD} text-ink`}>
              <option value="all">{text.all}</option>
              {KINDS.map((item) => (
                <option key={item} value={item}>
                  {graphMessages.kinds[item]}
                </option>
              ))}
            </select>
          </label>
        </form>
        <p role="status" className="m-0 mt-2 text-[13px] text-ink-2">
          {status}
        </p>
        <KindKey className="mt-1" />
        {/* relative: 줄마다 있는 숨긴 글자(absolute)가 목록 안에서 잘리게 한다. 없으면 화면 아래가 늘어난다. */}
        <ul aria-label={text.results} className="relative m-0 mt-1 max-h-[40vh] list-none overflow-y-auto p-0 lg:max-h-none lg:min-h-0 lg:flex-1">
          {shown.map((node) => (
            <li key={node.id}>
              <a
                href={writeAddress(node.id)}
                title={node.name}
                lang={koreanLang(node.name, language)}
                aria-current={node.id === selectedId ? "true" : undefined}
                className="flex min-h-8 min-w-0 items-center gap-2 rounded-[3px] px-1 text-ink hover:bg-surface-2 aria-[current=true]:bg-accent-soft"
              >
                <KindShape kind={node.kind} />
                <NodeName node={node} className="truncate" />
              </a>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
