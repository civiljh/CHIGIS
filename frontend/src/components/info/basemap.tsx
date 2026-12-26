import type { ReactNode } from "react";
import { ExternalLink } from "@/components/ui";
import { DEFAULT_BASEMAP_STYLE_URL } from "@/lib/map/basemap-style";
import { messages } from "@/lib/messages";

/** 배경지도의 출처 표기. "지도 정보"의 표와 "자료 출처"의 한 줄이 함께 쓴다. */
export function BasemapCredit({ styleUrl }: { styleUrl: string }) {
  const text = messages.info.data;
  if (styleUrl !== DEFAULT_BASEMAP_STYLE_URL) return <>{text.customBasemap.credit}</>;
  return (
    <>
      {text.defaultBasemap.creditPrefix}{" "}
      <ExternalLink href={text.defaultBasemap.creditOpenMapTilesUrl}>
        {text.defaultBasemap.creditOpenMapTilesText}
      </ExternalLink>{" "}
      {text.defaultBasemap.creditMiddle}{" "}
      <ExternalLink href={text.defaultBasemap.creditOsmUrl}>{text.defaultBasemap.creditOsmText}</ExternalLink>
    </>
  );
}

function DataRow({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-2 border-t border-line py-1.5 first:border-t-0">
      <dt className="text-ink-2">{term}</dt>
      <dd className="m-0 min-w-0 break-words">{children}</dd>
    </div>
  );
}

export function BasemapTable({ styleUrl }: { styleUrl: string }) {
  const text = messages.info.data;
  const rows = text.rows;
  const isDefaultStyle = styleUrl === DEFAULT_BASEMAP_STYLE_URL;

  return (
    <dl className="m-0 rounded-[3px] border border-line px-2">
      <DataRow term={rows.name}>
        {isDefaultStyle ? text.defaultBasemap.name : text.customBasemap.name}
      </DataRow>
      <DataRow term={rows.provider}>
        {isDefaultStyle ? (
          <ExternalLink href={text.defaultBasemap.providerUrl}>{text.defaultBasemap.providerText}</ExternalLink>
        ) : (
          text.customBasemap.provider
        )}
      </DataRow>
      <DataRow term={rows.credit}>
        <BasemapCredit styleUrl={styleUrl} />
      </DataRow>
      <DataRow term={rows.purpose}>{text.purposeText}</DataRow>
      <DataRow term={rows.crs}>{text.crsText}</DataRow>
      <DataRow term={rows.status}>{text.statusText}</DataRow>
      <DataRow term={rows.retrieved}>{text.retrievedText}</DataRow>
      <DataRow term={rows.terms}>
        {isDefaultStyle ? text.defaultBasemap.terms : text.customBasemap.terms}
      </DataRow>
    </dl>
  );
}
