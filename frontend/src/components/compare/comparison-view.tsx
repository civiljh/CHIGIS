/** 비교표 그리기. 640px 이상은 표, 좁은 화면은 항목마다 구역별 값을 쌓은 목록이다(내용은 같다). */
import { useId } from "react";
import { LevelBar, Notice } from "@/components/ui";
import { useMediaQuery } from "@/hooks/use-media-query";
import type { CompareCell, CompareGroup, Comparison } from "@/lib/compare/content";
import { compareMessages } from "@/lib/compare/messages";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";

const TABLE_QUERY = "(min-width: 640px)";

function CellContent({ cell }: { cell: CompareCell }) {
  const language = useLanguage();
  if (cell.kind === "shares") {
    return (
      // 막대의 이름은 열 머리글과 행 머리글이 이미 말하므로 눈에는 감추고 화면 낭독기에만 남긴다.
      <div className="[&>div>p]:sr-only">
        <LevelBar metric={cell.metric} shares={cell.shares} label={cell.label} />
      </div>
    );
  }
  return (
    <>
      {cell.lines.map((line, index) => (
        <p key={index} className="m-0">
          {mixedText(line, language)}
        </p>
      ))}
    </>
  );
}

function CompareTable({ comparison }: { comparison: Comparison }) {
  const language = useLanguage();
  const { labels, groups } = comparison;
  // 긴 표를 내려도 구역 이름이 보이게, 열 머리글은 대화상자 제목(h-12) 아래에 붙여 둔다.
  const head = "sticky top-12 z-10 border-b border-ink-2 bg-surface";
  return (
    <table className="mt-3 w-full table-fixed border-separate border-spacing-0 text-[13px]">
      <caption className="sr-only">{mixedText(compareMessages.caption(labels.join(", ")), language)}</caption>
      <colgroup>
        <col className="w-28 md:w-40" />
        {labels.map((label, index) => (
          <col key={index} />
        ))}
      </colgroup>
      <thead>
        <tr>
          <td className={head} />
          {labels.map((label, index) => (
            <th
              key={index}
              scope="col"
              className={`${head} px-2 py-1 text-left align-bottom text-[14px] font-semibold wrap-anywhere`}
            >
              {mixedText(label, language)}
            </th>
          ))}
        </tr>
      </thead>
      {groups.map((group) => (
        <tbody key={group.key}>
          <tr>
            <th scope="rowgroup" colSpan={labels.length + 1} className="border-b border-ink-2 pb-1 pt-4 text-left">
              <span className="text-[14px] font-semibold">{group.heading}</span>
              {group.hint ? <span className="block font-normal text-ink-2">{group.hint}</span> : null}
            </th>
          </tr>
          {group.rows.map((row) => (
            <tr key={row.key}>
              <th scope="row" className="border-b border-line py-1 pr-2 text-left align-top font-normal text-ink-2">
                {mixedText(row.label, language)}
              </th>
              {row.cells.map((cell, index) => (
                <td key={index} className="border-b border-line px-2 py-1 align-top tabular-nums wrap-anywhere">
                  <CellContent cell={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      ))}
    </table>
  );
}

function StackedGroup({ group, labels }: { group: CompareGroup; labels: readonly string[] }) {
  const language = useLanguage();
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="mt-4">
      <h3 id={headingId} className="m-0 border-b border-ink-2 pb-1 text-[14px] font-semibold">
        {group.heading}
      </h3>
      {group.hint ? <p className="m-0 mt-1 text-[13px] text-ink-2">{group.hint}</p> : null}
      {group.rows.map((row) => (
        <div key={row.key} className="border-b border-line py-2">
          <h4 className="m-0 mb-1 text-[13px] font-medium text-ink-2">{mixedText(row.label, language)}</h4>
          <dl className="m-0 flex flex-col gap-1">
            {row.cells.map((cell, index) => {
              // 한 줄짜리 값은 이름 옆(오른쪽 끝)에 두고, 여러 줄과 등급 막대는 이름 아래에 둔다.
              // 옆에 안 들어가 내려간 긴 값은 justify-between 때문에 왼쪽에서 시작한다.
              const beside = cell.kind === "text" && cell.lines.length === 1;
              return (
                <div key={index} className={beside ? "flex flex-wrap justify-between gap-x-3" : undefined}>
                  <dt className="min-w-0 font-medium wrap-anywhere">{mixedText(labels[index]!, language)}</dt>
                  <dd className={`m-0 min-w-0 wrap-anywhere ${beside ? "tabular-nums" : "text-[13px]"}`}>
                    <CellContent cell={cell} />
                  </dd>
                </div>
              );
            })}
          </dl>
        </div>
      ))}
    </section>
  );
}

export function ComparisonView({ comparison }: { comparison: Comparison }) {
  const language = useLanguage();
  const table = useMediaQuery(TABLE_QUERY, true);
  return (
    <>
      {language === "en" && comparison.hasHeritageNames ? (
        <p className="m-0 mt-3 text-[13px] text-ink-2">{ENGLISH_NOTES.names}</p>
      ) : null}
      {comparison.statusTags.map((tag) => (
        <p
          key={tag}
          className="m-0 mr-1 mt-3 inline-block rounded-[3px] border border-warn-ink/40 bg-warn-soft px-1.5 text-[13px] text-warn-ink"
        >
          {tag}
        </p>
      ))}
      {comparison.notices.length > 0 ? (
        <div className="mt-2 flex flex-col gap-1">
          {comparison.notices.map((notice) => (
            <Notice key={notice} tone="warn">
              {notice}
            </Notice>
          ))}
        </div>
      ) : null}
      {table ? (
        <CompareTable comparison={comparison} />
      ) : (
        comparison.groups.map((group) => <StackedGroup key={group.key} group={group} labels={comparison.labels} />)
      )}
      <p className="m-0 mt-4 font-medium">{compareMessages.disclaimer}</p>
      <p className="m-0 mt-1 text-[13px] text-ink-2">
        {compareMessages.analysisId(comparison.analysisId)} ·{" "}
        {mixedText(compareMessages.analyzedOn(comparison.analyzedOn), language)}
      </p>
    </>
  );
}
