import { useId, type ReactNode } from "react";
import { SidePanel } from "@/components/side-panel";
import { ExternalLink, Section } from "@/components/ui";
import { ModelComparisonSection } from "@/components/validation/model-comparison";
import { ValidationSummary } from "@/components/validation/validation-summary";
import type { SourceInfo } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { DEFAULT_BASEMAP_STYLE_URL } from "@/lib/map/basemap-style";
import { BASEMAP_STYLE_URL } from "@/lib/map/config";
import { messages } from "@/lib/messages.ko";
import { qualityMessages } from "@/lib/quality/messages.ko";
import { useMapStore } from "@/lib/store";

interface InfoPanelProps {
  open: boolean;
  explicit: boolean;
  onClose: () => void;
  /** 화면에 쓰는 배경지도 스타일 주소. 기본 주소가 아니면 출처 설명을 일반 문구로 바꾼다. */
  styleUrl?: string;
}

const info = messages.info;

function DataRow({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-2 border-t border-line py-1.5 first:border-t-0">
      <dt className="text-ink-2">{term}</dt>
      <dd className="m-0 min-w-0 break-words">{children}</dd>
    </div>
  );
}

function BasemapData({ styleUrl }: { styleUrl: string }) {
  const rows = info.data.rows;
  const isDefaultStyle = styleUrl === DEFAULT_BASEMAP_STYLE_URL;
  const text = info.data;

  return (
    <dl className="m-0 mt-2 rounded-[3px] border border-line px-2">
      <DataRow term={rows.name}>
        {isDefaultStyle ? text.defaultBasemap.name : text.customBasemap.name}
      </DataRow>
      <DataRow term={rows.provider}>
        {isDefaultStyle ? (
          <ExternalLink href={text.defaultBasemap.providerUrl}>
            {text.defaultBasemap.providerText}
          </ExternalLink>
        ) : (
          text.customBasemap.provider
        )}
      </DataRow>
      <DataRow term={rows.credit}>
        {isDefaultStyle ? (
          <>
            {text.defaultBasemap.creditPrefix}{" "}
            <ExternalLink href={text.defaultBasemap.creditOpenMapTilesUrl}>
              {text.defaultBasemap.creditOpenMapTilesText}
            </ExternalLink>{" "}
            {text.defaultBasemap.creditMiddle}{" "}
            <ExternalLink href={text.defaultBasemap.creditOsmUrl}>
              {text.defaultBasemap.creditOsmText}
            </ExternalLink>
          </>
        ) : (
          text.customBasemap.credit
        )}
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

/** 분석에 쓴 자료. 출처 표기는 서버가 준 문장을 그대로 적는다. */
function AnalysisSources({ sources }: { sources: readonly SourceInfo[] }) {
  const headingId = useId();
  return (
    <>
      <h4 id={headingId} className="m-0 mt-3 text-[14px] font-semibold">
        {info.data.analysisHeading}
      </h4>
      <ul aria-labelledby={headingId} className="m-0 mt-1 list-none p-0">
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
    </>
  );
}

function lead(basemapNone: boolean, withAnalysis: boolean): string {
  if (withAnalysis) return basemapNone ? info.data.leadAnalysisOnly : info.data.leadWithAnalysis;
  return basemapNone ? info.data.leadNone : info.data.lead;
}

export function InfoPanel({ open, explicit, onClose, styleUrl = BASEMAP_STYLE_URL }: InfoPanelProps) {
  const basemap = useMapStore((state) => state.basemap);
  const meta = useMapStore((state) => (state.metaState.status === "ready" ? state.metaState.meta : null));

  return (
    <SidePanel id="info" side="right" title={info.title} open={open} explicit={explicit} onClose={onClose}>
      <Section heading={info.purpose.heading}>
        {info.purpose.body.map((paragraph) => (
          <p key={paragraph} className="m-0 mb-2 last:mb-0">
            {paragraph}
          </p>
        ))}
      </Section>

      <Section heading={info.limits.heading}>
        <ul className="m-0 list-disc space-y-1 pl-5">
          {info.limits.items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </Section>

      <Section heading={info.metrics.heading}>
        <p className="m-0 mb-2">{info.metrics.intro}</p>
        <dl className="m-0 space-y-2">
          {info.metrics.items.map((item) => (
            <div key={item.name}>
              <dt className="font-medium">{item.name}</dt>
              <dd className="m-0 text-ink-2">{item.meaning}</dd>
            </div>
          ))}
        </dl>
      </Section>

      {meta ? (
        <Section heading={info.analysisLimits.heading}>
          <ul className="m-0 list-disc space-y-1 pl-5">
            {meta.limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Section>
      ) : null}
      {meta ? <ValidationSummary validation={meta.validation} /> : null}
      {meta ? <ModelComparisonSection comparison={meta.model_comparison} /> : null}

      <Section heading={info.data.heading}>
        <p className="m-0">{lead(basemap === "none", meta !== null)}</p>
        {meta ? <h4 className="m-0 mt-2 text-[14px] font-semibold">{info.data.basemapHeading}</h4> : null}
        <BasemapData styleUrl={styleUrl} />
        {meta ? <AnalysisSources sources={meta.sources} /> : null}
        <p className="m-0 mt-3">
          <ExternalLink href="/quality/">{qualityMessages.infoLink}</ExternalLink>
        </p>
      </Section>
    </SidePanel>
  );
}
