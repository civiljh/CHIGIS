/** "알아 둘 것과 출처": 서버가 준 한계와 출처, 라벨을 누가 읽었는지, 모형 */
import { useId } from "react";
import { PANEL } from "@/components/graph/panel";
import { foreignLang } from "@/components/zone/server-text";
import type { OldmapResult } from "@/lib/api/oldmap";
import type { Language } from "@/lib/i18n/language";
import { count } from "@/lib/oldmap/format";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import { Server } from "./server-text";

function ServerList({ items, language }: { items: readonly string[]; language: Language }) {
  return (
    <ul className="m-0 mt-1 list-disc pl-5 text-[13px]">
      {items.map((item) => (
        <li key={item} lang={foreignLang(item, language)} className="break-words">
          {item}
        </li>
      ))}
    </ul>
  );
}

const TITLE = "m-0 mt-2 text-[13px] font-semibold";

export function AboutSection({ result, language }: { result: OldmapResult; language: Language }) {
  const headingId = useId();
  const { labels, model } = result;

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.about.heading}
      </h2>
      <h3 className={TITLE}>{text.about.notes}</h3>
      <ServerList items={result.notes} language={language} />
      <h3 className={TITLE}>{text.about.labels}</h3>
      <p className="m-0 mt-1 text-[13px]">{labels.expert_review ? text.about.reviewed : text.about.unreviewed}</p>
      <p className="m-0 text-[13px] text-ink-2">
        {text.about.labelCounts(
          count(labels.train_cells),
          count(labels.test_cells),
          count(labels.test_windows),
          count(labels.random_cells),
        )}
      </p>
      <h3 className={TITLE}>{text.about.model}</h3>
      <p className="m-0 mt-1 break-words text-[13px]">{text.about.modelValue(model.name, count(model.parameters))}</p>
      <h3 className={TITLE}>{text.about.source}</h3>
      <ServerList items={result.attribution} language={language} />
      <p className="m-0 mt-1 text-[13px]">
        <span className="text-ink-2">{text.about.license}: </span>
        <Server>{result.license}</Server>
      </p>
    </section>
  );
}
