import { useId } from "react";
import { ExternalLink } from "@/components/ui";
import type { HistoryMap, Meta, SourceInfo } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { historyMessages } from "@/lib/histmap/messages";
import { useHistoryStore } from "@/lib/histmap/store";
import { infoMessages } from "@/lib/info/messages";
import { messages } from "@/lib/messages";
import { qualityMessages } from "@/lib/quality/messages";
import { AddressSourcesItem } from "./address-info";
import { BasemapCredit } from "./basemap";
import { InfoItem } from "./info-item";

/** 분석에 쓴 자료. 출처 표기는 서버가 준 문장을 그대로 적는다. */
function AnalysisSources({ sources }: { sources: readonly SourceInfo[] }) {
  const headingId = useId();
  const info = messages.info;
  return (
    <InfoItem title={info.data.analysisHeading} headingId={headingId}>
      <ul aria-labelledby={headingId} className="m-0 list-none p-0">
        {sources.map((source) => (
          <li key={source.dataset_id} className="border-t border-line py-1.5 first:border-t-0">
            <p className="m-0 font-medium">{source.title}</p>
            {source.attribution.length > 0 ? (
              source.attribution.map((line) => (
                <p key={line} className="m-0 whitespace-pre-line break-words">
                  {line}
                </p>
              ))
            ) : (
              <p className="m-0 text-ink-2">{info.data.noAttribution}</p>
            )}
            <p className="m-0 text-[13px] text-ink-2">
              {source.retrieved_at ? info.retrievedAt(formatDate(source.retrieved_at)) : info.noRetrieved}
            </p>
          </li>
        ))}
      </ul>
    </InfoItem>
  );
}

/** 지도 위에 겹쳐 보는 옛 지형도의 출처와 이용 조건 */
function OverlaySource({ map }: { map: HistoryMap }) {
  return (
    <InfoItem title={infoMessages.sources.overlayHeading}>
      <p className="m-0 font-medium">{infoMessages.sources.overlayName}</p>
      {map.attribution.map((line) => (
        <p key={line} className="m-0 break-words">
          {line}
        </p>
      ))}
      <p className="m-0 text-[13px] text-ink-2">
        {historyMessages.license}: {map.license}
      </p>
    </InfoItem>
  );
}

function lead(basemapNone: boolean, withAnalysis: boolean): string {
  const data = messages.info.data;
  if (withAnalysis) return basemapNone ? data.leadAnalysisOnly : data.leadWithAnalysis;
  return basemapNone ? data.leadNone : data.lead;
}

interface SourcesGroupProps {
  meta: Meta | null;
  styleUrl: string;
  basemapNone: boolean;
}

/** "자료 출처": 분석에 쓴 자료, 겹쳐 보는 자료, 주소 찾기에 쓴 자료, 배경지도 */
export function SourcesGroup({ meta, styleUrl, basemapNone }: SourcesGroupProps) {
  const history = useHistoryStore((state) => state.load);

  return (
    <>
      <p className="m-0">{lead(basemapNone, meta !== null)}</p>
      {meta ? <AnalysisSources sources={meta.sources} /> : null}
      {history.status === "ready" ? <OverlaySource map={history.map} /> : null}
      <AddressSourcesItem />
      <InfoItem title={messages.info.data.basemapHeading}>
        <p className="m-0">
          <BasemapCredit styleUrl={styleUrl} />
        </p>
      </InfoItem>
      <p className="m-0 mt-5">
        <ExternalLink href="/quality/">{qualityMessages.infoLink}</ExternalLink>
      </p>
    </>
  );
}
