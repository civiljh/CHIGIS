"use client";

import { useId, type RefObject } from "react";
import { Button } from "@/components/button";
import type { Meta } from "@/lib/api";
import { entityFacts, heritageFacts } from "@/lib/graph/describe";
import { diagramOf } from "@/lib/graph/diagram";
import { graphMessages } from "@/lib/graph/messages";
import type { GraphIndex, NodeRef } from "@/lib/graph/model";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import type { Loaded } from "@/lib/quality/use-request";
import { RelationDiagram } from "./diagram";
import { Evidence } from "./evidence";
import { LocationFigure } from "./location-figure";
import { NodeName } from "./node-name";
import { PANEL, Panel } from "./panel";
import { PathSection } from "./path-section";
import { KindShape } from "./shape";

const text = graphMessages;

interface SelectedViewProps {
  index: GraphIndex;
  node: NodeRef;
  to: string | null;
  meta: Loaded<Meta>;
  titleRef: RefObject<HTMLHeadingElement | null>;
  pathHeadingRef: RefObject<HTMLHeadingElement | null>;
  pathInputRef: RefObject<HTMLInputElement | null>;
  onSwap: () => void;
  onClear: () => void;
}

/** 위치 그림은 분석 정보의 경계가 있어야 한다. 없으면 이것만 빼고 나머지는 그대로 보인다. */
function Location({ index, meta, node, connected }: Pick<SelectedViewProps, "index" | "meta" | "node"> & { connected: readonly string[] }) {
  if (meta.status === "loading") {
    return (
      <p role="status" className="m-0 mt-2 text-ink-2">
        {text.location.loading}
      </p>
    );
  }
  if (meta.status === "failed") return <p className="m-0 mt-2 text-ink-2">{text.location.failed}</p>;
  return (
    <LocationFigure
      boundaryUrl={meta.data.layers.boundary.url}
      index={index}
      selected={node.kind === "heritage" ? node.id : null}
      connected={connected}
    />
  );
}

export function SelectedView(props: SelectedViewProps) {
  const { index, node, to, meta, titleRef, pathHeadingRef, pathInputRef, onSwap, onClear } = props;
  const language = useLanguage();
  const titleId = useId();
  const site = node.kind === "heritage" ? index.heritage.get(node.id)! : null;
  const facts = site ? heritageFacts(site) : entityFacts(index.entities.get(node.id)!);
  const diagram = diagramOf(index, node);
  const columns =
    node.kind === "heritage"
      ? {
          left: { heading: text.diagram.names, empty: text.diagram.noNames },
          right: { heading: text.diagram.neighbors, empty: text.diagram.noNeighbors },
        }
      : {
          left: { heading: text.diagram.companions, empty: text.diagram.noCompanions },
          right: { heading: text.diagram.mentioning, empty: text.diagram.noMentioning },
        };

  return (
    <article aria-labelledby={titleId}>
      <div className={PANEL}>
        <h2 id={titleId} ref={titleRef} tabIndex={-1} className="m-0 flex items-center gap-2 text-[16px] font-semibold">
          <KindShape kind={node.kind} />
          <NodeName node={node} className="min-w-0 wrap-anywhere" />
        </h2>
        <p className="m-0 mt-1 text-ink-2">{mixedText(facts.join(" · "), language)}</p>
        {site?.relocated ? <p className="m-0 mt-1">{text.facts.relocated}</p> : null}
        <Button className="mt-2" onClick={() => pathInputRef.current?.focus()}>
          {text.path.jump}
        </Button>
      </div>
      <Panel heading={text.diagram.heading} level={3}>
        {/* 다른 항목으로 옮기면 펼친 목록을 처음으로 되돌린다. */}
        <RelationDiagram key={node.id} diagram={diagram} center={node} left={columns.left} right={columns.right} />
      </Panel>
      <Panel heading={text.location.heading} level={3}>
        <Location index={index} meta={meta} node={node} connected={diagram.right.map((row) => row.node.id)} />
      </Panel>
      <Panel heading={text.evidence.heading} level={3}>
        <Evidence key={node.id} index={index} node={node} />
      </Panel>
      <PathSection
        index={index}
        from={node}
        to={to}
        headingRef={pathHeadingRef}
        inputRef={pathInputRef}
        onSwap={onSwap}
        onClear={onClear}
      />
    </article>
  );
}
