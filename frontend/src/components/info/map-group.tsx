import type { Meta, SourceInfo } from "@/lib/api";
import { formatCount, formatDate } from "@/lib/format";
import { useHistoryStore } from "@/lib/histmap/store";
import { referenceSources } from "@/lib/info/content";
import { infoMessages } from "@/lib/info/messages";
import { messages } from "@/lib/messages";
import { BasemapTable } from "./basemap";
import { HistoryMapInfo } from "./history-map-info";
import { InfoItem } from "./info-item";

/** 자료의 이름과 수집일 */
function material({ title, retrieved_at }: SourceInfo): string {
  const collected = retrieved_at ? messages.info.retrievedAt(formatDate(retrieved_at)) : messages.info.noRetrieved;
  return infoMessages.map.material(title, collected);
}

function Fact({ term, children }: { term: string; children: string }) {
  return (
    <div>
      <dt className="font-medium">{term}</dt>
      <dd className="m-0 break-words text-ink-2">{children}</dd>
    </div>
  );
}

/** 지도에 칠하는 분석 결과와 겹쳐 그리는 참고 자료의 만든 때와 출처 */
function AnalysisFacts({ meta }: { meta: Meta }) {
  const text = infoMessages.map;
  const { zones, base } = referenceSources(meta.sources);
  const { analysis, grid } = meta;
  return (
    <dl className="m-0 space-y-2">
      <Fact term={text.metricsTerm}>
        {text.computed(formatCount(grid.cell_size_m), formatDate(analysis.created_at), analysis.analysis_id)}
      </Fact>
      {zones ? <Fact term={text.zonesTerm}>{material(zones)}</Fact> : null}
      {base ? <Fact term={text.baseTerm}>{material(base)}</Fact> : null}
    </dl>
  );
}

/** "지도 정보": 옛 지형도, 배경지도, 표고와 경사, 분석 결과와 참고 자료 */
export function MapGroup({ meta, styleUrl }: { meta: Meta | null; styleUrl: string }) {
  const history = useHistoryStore((state) => state.load);
  const text = infoMessages.map;

  return (
    <>
      {history.status === "ready" ? (
        <InfoItem title={text.historyHeading}>
          <HistoryMapInfo map={history.map} />
        </InfoItem>
      ) : null}
      <InfoItem title={messages.info.data.basemapHeading}>
        <BasemapTable styleUrl={styleUrl} />
      </InfoItem>
      {meta ? (
        <InfoItem title={text.terrainHeading}>
          <p className="m-0">{text.terrain}</p>
        </InfoItem>
      ) : null}
      {meta ? (
        <InfoItem title={text.analysisHeading}>
          <AnalysisFacts meta={meta} />
        </InfoItem>
      ) : null}
    </>
  );
}
