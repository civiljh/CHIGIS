import { formatCount } from "@/lib/format";
import { graphMessages } from "@/lib/graph/messages";
import { nodeOf, type GraphIndex } from "@/lib/graph/model";
import { widespreadNames } from "@/lib/graph/neighbors";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { NodeLink } from "./node-link";
import { Panel } from "./panel";

const text = graphMessages.overview;
const TOP = 10;

function Rows({ rows }: { rows: readonly (readonly [term: string, value: string, note?: string])[] }) {
  return (
    <dl className="m-0 mt-2">
      {rows.map(([term, value, note]) => (
        <div key={term} className="flex flex-wrap justify-between gap-x-3 border-b border-line py-1">
          <dt className="text-ink-2">{term}</dt>
          <dd className="m-0 text-right tabular-nums">
            {value}
            {note === undefined ? null : <span className="block text-[13px] text-ink-2">{note}</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** 고르지 않았을 때: 자료의 규모와 여러 유산에 나오는 이름. 순서는 나온 유산 수이며 순위가 아니다. */
export function Overview({ index }: { index: GraphIndex }) {
  const language = useLanguage();
  const { summary, entities } = index.result;
  const count = (kind: string) => formatCount(entities.filter((entity) => entity.kind === kind).length);
  const widespread = widespreadNames(index, TOP);
  const ambiguous = summary.ambiguous_names;

  return (
    <>
      <Panel heading={text.heading} level={2}>
        <Rows
          rows={[
            [text.heritage, text.sites(formatCount(summary.heritage_count))],
            [
              text.entities,
              text.names(formatCount(summary.entity_count)),
              text.entityParts(count("person"), count("temple"), count("text")),
            ],
            [text.mentions, text.links(formatCount(summary.mention_count))],
            [text.relations, text.links(formatCount(summary.relation_count))],
          ]}
        />
      </Panel>
      <Panel heading={text.widespread} level={2}>
        {widespread.length === 0 ? (
          <p className="m-0 mt-2">{text.noWidespread}</p>
        ) : (
          <ul className="m-0 mt-2 list-none p-0">
            {widespread.map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-3 border-b border-line">
                <NodeLink node={nodeOf(index, item.id)!} />
                <span className="shrink-0 text-[13px] text-ink-2 tabular-nums">
                  {text.widespreadCount(formatCount(item.heritage))}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Panel>
      <Panel heading={text.gaps} level={2}>
        <Rows
          rows={[
            [text.withoutName, text.places(formatCount(summary.heritage_without_mention))],
            [text.withoutAny, text.places(formatCount(summary.heritage_without_relation))],
          ]}
        />
      </Panel>
      <Panel heading={text.ambiguous} level={2}>
        {ambiguous.length === 0 ? (
          <p className="m-0 mt-2">{text.noAmbiguous}</p>
        ) : (
          <>
            <p className="m-0 mt-2">
              {mixedText(
                ambiguous
                  .map((item) => {
                    // 영어 화면에서는 원래 한국어 이름을 괄호로 곁들인다(한 줄로 잇는 목록이라 아래에 둘 자리가 없다).
                    const original = "name_ko" in item && typeof item.name_ko === "string" ? item.name_ko : undefined;
                    const name = language === "en" && original ? `${item.name} (${original})` : item.name;
                    return text.ambiguousCount(name, formatCount(item.count));
                  })
                  .join(", "),
                language,
              )}
            </p>
            <p className="m-0 mt-1 text-[13px] text-ink-2">{text.ambiguousNote}</p>
          </>
        )}
      </Panel>
    </>
  );
}
