"use client";

import { useMemo, useState, type FormEvent, type Ref } from "react";
import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import { formatCount } from "@/lib/format";
import { writeAddress } from "@/lib/graph/address";
import { spatialSentence } from "@/lib/graph/describe";
import { graphMessages } from "@/lib/graph/messages";
import { allNodes, nodeOf, type GraphIndex, type NodeRef } from "@/lib/graph/model";
import { findPath, pathSteps, type PathStep } from "@/lib/graph/path";
import { searchNodes } from "@/lib/graph/search";
import { marksOf } from "@/lib/graph/sentences";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { NodeLink } from "./node-link";
import { NodeName } from "./node-name";
import { Panel } from "./panel";
import { SentenceText, Source } from "./sentence-text";
import { KindShape } from "./shape";

const text = graphMessages.path;
const finder = graphMessages.finder;

/** 고를 수 있게 보이는 결과 수 */
const LIMIT = 10;

/** 단계를 이은 것: 글이면 문장 하나, 도형이면 거리나 겹침 */
function Reason({ index, step }: { index: GraphIndex; step: PathStep }) {
  const language = useLanguage();
  if (step.kind === "spatial") {
    const from = index.heritage.get(step.from)!.name;
    const to = index.heritage.get(step.to)!.name;
    return <p className="m-0">{mixedText(spatialSentence(step.link, from, to), language)}</p>;
  }
  const site = index.heritage.get(step.heritage)!;
  const occurrence = step.occurrence;
  if (occurrence === null) return <p className="m-0">{mixedText(text.nameOnly(site.name), language)}</p>;
  return (
    <>
      <p className="m-0 text-[13px] text-ink-2">{mixedText(text.sentenceFrom(site.name), language)}</p>
      <SentenceText
        index={index}
        sentence={index.sentencesOf(step.heritage)[occurrence.sentence]!}
        marks={marksOf(index, step.heritage, occurrence.sentence)}
        selected={step.entity}
      />
      <Source />
    </>
  );
}

function Found({ index, from, target }: { index: GraphIndex; from: NodeRef; target: NodeRef }) {
  const language = useLanguage();
  const path = useMemo(() => findPath(index, from.id, target.id), [index, from.id, target.id]);
  if (path === null) return <p className="m-0 mt-2">{text.none}</p>;
  const steps = pathSteps(index, path);
  return (
    <>
      <p className="m-0 mt-2 font-medium">
        {mixedText(text.between(from.name, target.name), language)} · {text.steps(formatCount(steps.length))}
      </p>
      <ol className="m-0 mt-1 list-decimal pl-5">
        {steps.map((step) => (
          <li key={`${step.from} ${step.to}`} className="border-b border-line py-2">
            <p className="m-0 flex flex-wrap items-center gap-x-2">
              <NodeLink node={nodeOf(index, step.from)!} />
              <span aria-hidden="true">→</span>
              <NodeLink node={nodeOf(index, step.to)!} />
            </p>
            <Reason index={index} step={step} />
          </li>
        ))}
      </ol>
    </>
  );
}

interface PathSectionProps {
  index: GraphIndex;
  from: NodeRef;
  /** 주소의 두 번째 항목 */
  to: string | null;
  headingRef: Ref<HTMLHeadingElement>;
  inputRef: Ref<HTMLInputElement>;
  onSwap: () => void;
  onClear: () => void;
}

/** 두 번째 항목을 찾아 고르면 가장 적은 단계로 이은 길을 보인다. */
export function PathSection({ index, from, to, headingRef, inputRef, onSwap, onClear }: PathSectionProps) {
  // 다른 항목으로 옮기면 입력한 글자는 버린다.
  const [draft, setDraft] = useState({ from: from.id, query: "" });
  const query = draft.from === from.id ? draft.query : "";
  const setQuery = (value: string) => setDraft({ from: from.id, query: value });
  const nodes = useMemo(() => allNodes(index), [index]);
  const found = query.trim() === "" ? [] : searchNodes(nodes, query, "all").filter((node) => node.id !== from.id);
  const target = to === null ? null : nodeOf(index, to);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const first = found[0];
    if (!first) return;
    setQuery("");
    window.location.hash = writeAddress(from.id, first.id);
  };

  function result() {
    if (to === null) return null;
    if (target === null) return <Notice tone="warn">{graphMessages.unknownItem}</Notice>;
    if (target.id === from.id) return <p className="m-0 mt-2">{text.same}</p>;
    return <Found index={index} from={from} target={target} />;
  }

  return (
    <Panel heading={text.heading} level={3} headingRef={headingRef}>
      <p className="m-0 mt-1 text-[13px] text-ink-2">{text.note}</p>
      <form role="search" onSubmit={submit} className="mt-2">
        <label className="flex flex-col text-[13px] text-ink-2">
          {text.query}
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={finder.placeholder}
            autoComplete="off"
            className="h-8 w-full max-w-[24rem] rounded-[3px] border border-line bg-surface px-2 text-[14px] text-ink"
          />
        </label>
      </form>
      {query.trim() === "" ? null : (
        <>
          <p role="status" className="m-0 mt-1 text-[13px] text-ink-2">
            {found.length === 0
              ? finder.none
              : found.length > LIMIT
                ? finder.capped(formatCount(found.length), formatCount(LIMIT))
                : finder.count(formatCount(found.length))}
          </p>
          <ul aria-label={text.results} className="m-0 mt-1 list-none p-0">
            {found.slice(0, LIMIT).map((node) => (
              <li key={node.id}>
                <a
                  href={writeAddress(from.id, node.id)}
                  onClick={() => setQuery("")}
                  className="flex min-h-8 min-w-0 items-center gap-2 rounded-[3px] px-1 text-ink hover:bg-surface-2"
                >
                  <KindShape kind={node.kind} />
                  <NodeName node={node} className="min-w-0 wrap-anywhere" />
                </a>
              </li>
            ))}
          </ul>
        </>
      )}
      {result()}
      {to === null ? null : (
        <div className="mt-2 flex flex-wrap gap-2">
          {target !== null && target.id !== from.id ? <Button onClick={onSwap}>{text.swap}</Button> : null}
          <Button onClick={onClear}>{text.clear}</Button>
        </div>
      )}
    </Panel>
  );
}
