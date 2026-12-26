/**
 * "정보" 패널의 "한계점" 항목(접힘): 환경 유사도를 사전학습 위성 임베딩으로 다시 학습한 분류기로 바꿔 본 결과.
 * 결과를 만들지 않은 서버에서는 그리지 않는다. 내용은 처음 펼 때 받고, 비교한 방법은 위험도에 쓰지 않는다.
 */
import { useId, useState } from "react";
import { LoadFailed } from "@/components/quality/load-failed";
import { Disclosure, ExternalLink, Notice } from "@/components/ui";
import { AreaTable, HEADING, TextList, type Subheading } from "@/components/validation/comparison-table";
import { ServerText } from "@/components/zone/server-text";
import { getEmbedding, type EmbeddingResponse, type EmbeddingResult, type EmbeddingSource } from "@/lib/api/embedding";
import { bufferText } from "@/lib/cell-evidence/format";
import { evidenceMessages } from "@/lib/cell-evidence/messages";
import { COMPARISON_BUFFER_M } from "@/lib/cell-evidence/model-comparison";
import {
  adoptionMet,
  comparedMethods,
  embeddingTables,
  modelName,
  SCORE_KINDS,
  type ScoreKind,
} from "@/lib/embedding/content";
import { embeddingMessages } from "@/lib/embedding/messages";
import { showsFeature, useFeature } from "@/lib/features/use-feature";
import { formatCount, formatDistance } from "@/lib/format";
import { useRequest } from "@/lib/quality/use-request";

/** 펴기 전에는 요청하지 않는다. `useRequest`가 부르지만 끝나지 않는 약속이라 "받는 중"으로 남는다. */
const notYet = (): Promise<EmbeddingResponse> => new Promise(() => undefined);

/** 서버의 글. 영어 화면에 남은 한국어는 `lang="ko"`로 감싼다. */
const serverText = (text: string) => <ServerText>{text}</ServerText>;

/** 제목 아래의 짧은 말. 판정은 결과에 있어 받은 뒤에만 보인다. */
function Title({ result }: { result: EmbeddingResult | null }) {
  const { title, summary } = embeddingMessages;
  return (
    <>
      {title}
      {result === null ? null : (
        <>
          {" "}
          <span className="block break-keep text-[13px] font-normal text-ink-2">
            {adoptionMet(result) ? summary.met : summary.unmet}
          </span>
        </>
      )}
    </>
  );
}

function KindChoice({ kind, onChange }: { kind: ScoreKind; onChange: (kind: ScoreKind) => void }) {
  const name = useId();
  const text = embeddingMessages.kind;
  return (
    <fieldset className="m-0 min-w-0 border-0 p-0">
      <legend className="p-0 text-[13px] text-ink-2">{text.legend}</legend>
      <div className="flex flex-wrap gap-x-4">
        {SCORE_KINDS.map((value) => (
          <label key={value} className="flex min-h-8 cursor-pointer items-center gap-2">
            <input
              type="radio"
              name={name}
              checked={kind === value}
              onChange={() => onChange(value)}
              className="size-4 shrink-0 accent-accent"
            />
            {text[value]}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** 견준 방법마다 서버의 설명. 표의 "둘레 값" 따위가 무엇인지 알 수 있게 점수 선택과 관계없이 둔다. */
function Methods({ result, subheading: Heading }: { result: EmbeddingResult; subheading: Subheading }) {
  return (
    <div>
      <Heading className={HEADING}>{embeddingMessages.methods}</Heading>
      <dl className="m-0 space-y-1">
        {comparedMethods(result).map(({ key, name, description }) => (
          <div key={key}>
            <dt className="break-keep font-medium">{serverText(name)}</dt>
            <dd className="m-0 break-keep text-[13px] text-ink-2">{serverText(description)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** 1km 완충의 두 면적 표. 전체 지수와 환경 요소만 가운데 고른 것을 보인다. */
function Tables({ result, subheading }: { result: EmbeddingResult; subheading: Subheading }) {
  const [kind, setKind] = useState<ScoreKind>("full");
  const tables = embeddingTables(result, kind);
  const buffer = bufferText(COMPARISON_BUFFER_M);
  const interval = formatCount(result.interval_percent);
  if (tables === null) return <p>{embeddingMessages.noTables(buffer)}</p>;
  return (
    <>
      <p className="text-[13px] text-ink-2">{embeddingMessages.scope(buffer)}</p>
      <KindChoice kind={kind} onChange={setKind} />
      {tables.map((table) => (
        <AreaTable
          key={table.areaPercent}
          areaPercent={table.areaPercent}
          interval={interval}
          firstColumn={embeddingMessages.method}
          subheading={subheading}
          rows={table.rows.map((row) => ({
            ...row,
            name: serverText(row.name),
            note: row.referenceReason === null ? undefined : serverText(row.referenceReason),
          }))}
        />
      ))}
    </>
  );
}

/** 미리 정한 채택 기준, 판정, 그 이유. 충족해도 위험도에는 쓰지 않는다. */
function Adoption({ result, subheading: Heading }: { result: EmbeddingResult; subheading: Subheading }) {
  const text = evidenceMessages.comparison.adoption;
  return (
    <div>
      <Heading className={HEADING}>{text.heading}</Heading>
      <p className="m-0">{serverText(result.adoption.rule)}</p>
      {result.adoption.models.map(({ key, met, reasons }) => (
        <div key={key} className="mt-1">
          <p className="m-0 font-medium">{serverText(text.result(modelName(result, key), met ? text.met : text.unmet))}</p>
          <ul className="m-0 list-disc space-y-1 pl-5">
            {reasons.map((reason) => (
              <li key={reason}>{serverText(reason)}</li>
            ))}
          </ul>
        </div>
      ))}
      {adoptionMet(result) ? <p className="m-0 mt-1">{text.notApplied}</p> : null}
    </div>
  );
}

function Source({ source, subheading: Heading }: { source: EmbeddingSource; subheading: Subheading }) {
  const text = embeddingMessages.source;
  return (
    <div>
      <Heading className={HEADING}>{text.heading}</Heading>
      <p className="m-0 break-words">{serverText(source.title)}</p>
      {source.attribution.map((line) => (
        <p key={line} className="m-0 break-words">
          {serverText(line)}
        </p>
      ))}
      <p className="m-0">{text.license(source.license)}</p>
      <p className="m-0">
        <ExternalLink href={source.source_url}>{text.link}</ExternalLink>
      </p>
    </div>
  );
}

interface BodyProps {
  result: EmbeddingResult;
  /** 지금 분석의 ID */
  analysisId: string;
  subheading: Subheading;
}

function Body({ result, analysisId, subheading }: BodyProps) {
  const messages = embeddingMessages;
  const { findings, caveats } = evidenceMessages.validation;
  return (
    <div className="space-y-3">
      {result.analysis_id === analysisId ? null : (
        <Notice tone="warn">
          <p className="m-0">{messages.otherAnalysis(result.analysis_id)}</p>
        </Notice>
      )}
      <div>
        <p className="m-0">
          {messages.replaced(
            String(result.source.year),
            formatDistance(result.source.resolution_m),
            formatCount(result.site_count),
          )}
        </p>
        <p className="m-0">{messages.shareMeaning}</p>
      </div>
      <Methods result={result} subheading={subheading} />
      {/* 여기의 문단에는 m-0을 쓰지 않는다. 쓰면 space-y의 아래 간격이 없어진다. */}
      <Tables result={result} subheading={subheading} />
      <Adoption result={result} subheading={subheading} />
      <TextList heading={findings} items={result.findings} subheading={subheading} renderItem={serverText} />
      <TextList heading={caveats} items={result.caveats} subheading={subheading} renderItem={serverText} />
      <Source source={result.source} subheading={subheading} />
    </div>
  );
}

interface SectionProps {
  /** 지금 분석의 ID. 결과가 다른 분석의 것이면 알린다. */
  analysisId: string;
  /** 접는 제목의 단계 */
  level: 3 | 4;
}

function Section({ analysisId, level }: SectionProps) {
  const [open, setOpen] = useState(false);
  /** 한 번 편 뒤에는 접어도 결과를 둔다. */
  const [opened, setOpened] = useState(false);
  const { state, retry } = useRequest(opened ? getEmbedding : notYet);
  const result = state.status === "ready" ? state.data.result : null;
  // 받아 보니 결과가 없는 서버다.
  if (state.status === "ready" && result === null) return null;

  let content = <p className="m-0 text-ink-2">{embeddingMessages.loading}</p>;
  if (result !== null) {
    content = <Body result={result} analysisId={analysisId} subheading={level === 3 ? "h4" : "h5"} />;
  } else if (state.status === "failed") {
    content = (
      <LoadFailed
        title={embeddingMessages.failed}
        error={state.error}
        retryName={embeddingMessages.retryName}
        onRetry={retry}
      />
    );
  }

  return (
    <div className="mt-5">
      <Disclosure
        id="embedding-comparison"
        title={<Title result={result} />}
        headingLevel={level}
        open={open}
        onToggle={(next) => {
          setOpen(next);
          if (next) setOpened(true);
        }}
      >
        {opened ? content : null}
      </Disclosure>
    </div>
  );
}

interface EmbeddingComparisonSectionProps {
  analysisId: string;
  level?: 3 | 4;
}

export function EmbeddingComparisonSection({ analysisId, level = 3 }: EmbeddingComparisonSectionProps) {
  const feature = useFeature("embedding");
  // 깨진 결과도 제목을 보인다. 펴면 서버가 까닭을 말한다.
  return showsFeature(feature) ? <Section analysisId={analysisId} level={level} /> : null;
}
