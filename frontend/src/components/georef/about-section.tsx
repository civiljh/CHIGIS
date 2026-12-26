/** "알아 둘 것과 출처": 서버가 준 한계와 출처를 그대로 보이고, 방법의 설정을 적는다. */
import { useId } from "react";
import { PANEL } from "@/components/graph/panel";
import { foreignLang } from "@/components/zone/server-text";
import type { GeorefResult } from "@/lib/api/georef";
import { trimmedMeters } from "@/lib/georef/format";
import { georefMessages as text } from "@/lib/georef/messages";
import type { Language } from "@/lib/i18n/language";

interface AboutSectionProps {
  result: GeorefResult;
  language: Language;
}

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

export function AboutSection({ result, language }: AboutSectionProps) {
  const headingId = useId();
  const settings = [
    [text.about.window, trimmedMeters(result.settings.window_m)],
    [text.about.step, trimmedMeters(result.settings.step_m)],
    [text.about.search, text.about.searchValue(trimmedMeters(result.settings.search_m))],
  ] as const;

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.about.heading}
      </h2>
      <h3 className="m-0 mt-2 text-[13px] font-semibold">{text.about.notes}</h3>
      <ServerList items={result.notes} language={language} />
      <h3 className="m-0 mt-2 text-[13px] font-semibold">{text.about.method}</h3>
      <dl className="m-0 mt-1 grid grid-cols-[auto_1fr] gap-x-3 text-[13px]">
        {settings.map(([name, value]) => (
          <div key={name} className="contents">
            <dt className="text-ink-2">{name}</dt>
            <dd className="m-0 tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <h3 className="m-0 mt-2 text-[13px] font-semibold">{text.about.source}</h3>
      <ServerList items={result.attribution} language={language} />
      <p className="m-0 mt-1 text-[13px]">
        <span className="text-ink-2">{text.about.license}: </span>
        <span lang={foreignLang(result.license, language)}>{result.license}</span>
      </p>
    </section>
  );
}
