"use client";

import { useState } from "react";
import { Disclosure } from "@/components/ui";
import { formatCount } from "@/lib/format";
import { writeAddress } from "@/lib/graph/address";
import { graphMessages } from "@/lib/graph/messages";
import { nodeOf, type GraphIndex, type NodeRef } from "@/lib/graph/model";
import { heritageOfEntity } from "@/lib/graph/neighbors";
import { marksOf, sentencesWith } from "@/lib/graph/sentences";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { NodeLink } from "./node-link";
import { NodeName } from "./node-name";
import { SentenceText, Source } from "./sentence-text";

const text = graphMessages.evidence;

/** 이름을 골랐을 때 처음부터 펴 두는 유산 묶음 수 */
const OPEN = 6;

/** 고른 유산의 설명문에서 근거가 된 문장. 유산 이름에만 나온 이름은 따로 적는다. */
function HeritageEvidence({ index, code }: { index: GraphIndex; code: string }) {
  const sentences = index.sentencesOf(code);
  const inNameOnly = (index.mentionsOfHeritage.get(code) ?? []).filter((mention) => mention.occurrences.length === 0);
  if (sentences.length === 0 && inNameOnly.length === 0) return <p className="m-0 mt-2">{text.none}</p>;
  return (
    <>
      {sentences.length > 0 ? (
        <>
          <ol className="m-0 mt-2 list-none p-0">
            {sentences.map((sentence, at) => (
              <li key={at} className="border-b border-line py-2">
                <SentenceText index={index} sentence={sentence} marks={marksOf(index, code, at)} selected={null} />
              </li>
            ))}
          </ol>
          <Source />
        </>
      ) : null}
      {inNameOnly.length > 0 ? (
        <ul className="m-0 mt-2 list-none p-0">
          {inNameOnly.map((mention) => (
            <li key={mention.entity} className="flex flex-wrap items-center gap-x-2 border-b border-line">
              <NodeLink node={nodeOf(index, mention.entity)!} />
              <span className="text-[13px] text-ink-2">{text.nameOnly}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

/** 고른 이름이 나온 문장을 유산마다 묶는다. */
function EntityEvidence({ index, entity }: { index: GraphIndex; entity: string }) {
  const language = useLanguage();
  const [choices, setChoices] = useState<Readonly<Record<string, boolean>>>({});
  return (
    <div className="mt-2">
      {heritageOfEntity(index, entity).map((site, at) => {
        const found = sentencesWith(index, site.id, entity);
        const node = nodeOf(index, site.id)!;
        return (
          <Disclosure
            key={site.id}
            id={`evidence-${site.id}`}
            title={<NodeName node={node} className="min-w-0 wrap-anywhere" />}
            summary={found.length === 0 ? text.nameOnly : text.sentences(formatCount(found.length))}
            headingLevel={4}
            open={choices[site.id] ?? at < OPEN}
            onToggle={(open) => setChoices((current) => ({ ...current, [site.id]: open }))}
          >
            {found.length === 0 ? (
              <p className="m-0">{text.nameOnly}</p>
            ) : (
              <>
                {found.map((number) => (
                  <div key={number} className="border-b border-line py-1">
                    <SentenceText
                      index={index}
                      sentence={index.sentencesOf(site.id)[number]!}
                      marks={marksOf(index, site.id, number)}
                      selected={entity}
                    />
                  </div>
                ))}
                <Source />
              </>
            )}
            <a
              href={writeAddress(site.id)}
              className="inline-flex min-h-8 items-center text-ink underline decoration-ink-2 underline-offset-2"
            >
              <span className="sr-only">{mixedText(node.name, language)}</span>{" "}
              {text.openHeritage}
            </a>
          </Disclosure>
        );
      })}
    </div>
  );
}

export function Evidence({ index, node }: { index: GraphIndex; node: NodeRef }) {
  return node.kind === "heritage" ? (
    <HeritageEvidence index={index} code={node.id} />
  ) : (
    <EntityEvidence index={index} entity={node.id} />
  );
}
