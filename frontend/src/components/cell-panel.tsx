import { useId, useState, type MouseEvent, type ReactNode } from "react";
import { Button } from "@/components/button";
import { CellEvidence } from "@/components/cell-evidence/cell-evidence";
import { DataStatusChip } from "@/components/data-status";
import { HeritageRelationLink, isFirstOfCode } from "@/components/graph/relation-link";
import { SidePanel } from "@/components/side-panel";
import { LevelBadge, LimitedEvidenceTag, Notice } from "@/components/ui";
import type { CellDetail, HeritageRef, LevelValue, MetricKey } from "@/lib/api";
import { evidenceMessages } from "@/lib/cell-evidence/messages";
import { hasFarWarning } from "@/lib/cell-evidence/sentences";
import { formatLngLat } from "@/lib/coords";
import { formatDistance, formatScore } from "@/lib/format";
import { useLanguage } from "@/lib/i18n/language";
import { messages } from "@/lib/messages";
import { loadMeta } from "@/lib/meta-loader";
import { retrySelection } from "@/lib/selection";
import { useMapStore } from "@/lib/store";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";

const text = messages.cell;

interface CellPanelProps {
  open: boolean;
  explicit: boolean;
  onClose: (event: MouseEvent<HTMLButtonElement>) => void;
  /** 선택을 풀고 패널을 닫는다 */
  onClear: (event: MouseEvent<HTMLButtonElement>) => void;
}

/** 제목이 있는 작은 묶음 */
function Block({ heading, children }: { heading: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <div role="group" aria-labelledby={headingId} className="rounded-[3px] border border-line px-2.5 py-2">
      <h3 id={headingId} className="m-0 text-[14px] font-semibold">
        {heading}
      </h3>
      {children}
    </div>
  );
}

interface MetricBlockProps {
  metric: MetricKey;
  heading: string;
  value: LevelValue;
  meaning: string;
  /** 등급 옆에 붙이는 표시 */
  tag?: ReactNode;
  children?: ReactNode;
}

function MetricBlock({ metric, heading, value, meaning, tag, children }: MetricBlockProps) {
  return (
    <Block heading={heading}>
      <p className="m-0 flex flex-wrap items-baseline gap-x-2">
        <span className="text-[22px] font-semibold leading-8 tabular-nums">{formatScore(value.score)}</span>{" "}
        <LevelBadge metric={metric} level={value.level} label={value.label} />
        {tag ? <> {tag}</> : null}
      </p>
      <p className="m-0 text-[13px] text-ink-2">{meaning}</p>
      {children}
    </Block>
  );
}

const describeHeritage = (heritage: HeritageRef): string => `${heritage.name} (${heritage.designation})`;

/** 영어로 받은 유산의 원래 이름(`name_ko`). 영어 이름 아래에 작게 둔다. */
function KoreanName({ heritage }: { heritage: HeritageRef }) {
  return heritage.name_ko ? (
    <span lang="ko" className="block text-[13px] text-ink-2">
      {heritage.name_ko}
    </span>
  ) : null;
}

function DominantType({ cell }: { cell: CellDetail }) {
  const type = cell.types.find((item) => item.key === cell.risk.dominant_type) ?? cell.types[0];
  if (!type) return null;
  return (
    <Block heading={text.typeHeading}>
      <p className="m-0 flex flex-wrap items-baseline gap-x-2">
        <span>{type.name}</span>{" "}
        <span className="font-semibold tabular-nums">{formatScore(type.score)}</span>{" "}
        <LevelBadge metric="risk" level={type.level} label={type.label} />
      </p>
      {type.small_sample ? <p className="m-0 text-[13px] text-warn-ink">{messages.analysis.smallSample}</p> : null}
    </Block>
  );
}

function Nearest({ cell }: { cell: CellDetail }) {
  const { nearest } = cell.heritage;
  return (
    <Block heading={text.nearest}>
      {nearest ? (
        <>
          <p className="m-0">
            {describeHeritage(nearest)}
            <KoreanName heritage={nearest} />
            <span className="block text-[13px] text-ink-2">
              {text.zones[nearest.zone]} · {text.distance(formatDistance(nearest.distance_m))}
            </span>
          </p>
          <HeritageRelationLink code={nearest.code} name={nearest.name} />
        </>
      ) : (
        <p className="m-0 text-ink-2">{text.nearestNone}</p>
      )}
    </Block>
  );
}

/**
 * 격자 ID 아래의 버튼 줄: 격자 ID 복사와 `children`. 복사 결과는 버튼 아래의 늘 있는 알림 영역에 적어
 * 화면 낭독기에도 알린다.
 */
function CellIdActions({ cellId, children }: { cellId: string; children: ReactNode }) {
  const [result, setResult] = useState<"copied" | "failed" | null>(null);
  const copy = async () => {
    try {
      // https나 localhost가 아닌 주소에서는 `navigator.clipboard`가 없다. 그때도 실패로 알린다.
      await navigator.clipboard.writeText(cellId);
      setResult("copied");
    } catch {
      setResult("failed");
    }
  };

  return (
    <>
      <div className="mt-1 flex flex-wrap gap-2">
        <Button onClick={() => void copy()}>{evidenceMessages.copy.button}</Button>
        {children}
      </div>
      <span role="status" className={`block ${result === "failed" ? "text-warn-ink" : "text-ink-2"}`}>
        {result === null ? null : evidenceMessages.copy[result]}
      </span>
    </>
  );
}

/** 근거 화면. 분석 정보(`meta`)가 있어야 해서, 받는 중이거나 받지 못했으면 그렇다고 적는다. */
function Evidence({ cell }: { cell: CellDetail }) {
  const metaState = useMapStore((state) => state.metaState);

  if (metaState.status === "ready") return <CellEvidence cell={cell} meta={metaState.meta} />;
  if (metaState.status === "loading") return <p className="m-0 mt-3 text-ink-2">{evidenceMessages.meta.loading}</p>;
  return (
    <Notice tone="warn" title={evidenceMessages.meta.failed}>
      <p className="m-0">{metaState.message}</p>
      {/* 분석 결과가 아직 없다는 답은 다시 받아도 같다(레이어 패널과 같은 기준). */}
      {metaState.kind !== "not_ready" ? (
        <Button className="mt-2" aria-label={messages.analysis.retryName} onClick={() => void loadMeta()}>
          {messages.analysis.retry}
        </Button>
      ) : null}
    </Notice>
  );
}

function CellSummary({ cell, onClear }: { cell: CellDetail; onClear: CellPanelProps["onClear"] }) {
  const { lng, lat } = formatLngLat({ lng: cell.center.lon, lat: cell.center.lat });
  const { overlaps } = cell.heritage;
  // 영어 유산 이름을 보이면 이 화면에 한 번 알린다.
  const language = useLanguage();
  const englishNames = language === "en" && [...overlaps, cell.heritage.nearest].some((item) => item?.name_ko);
  const environment = [formatScore(cell.environment.score), cell.environment.label] as const;
  const names = messages.analysis.options;

  return (
    <div className="flex flex-col gap-2">
      {overlaps.length > 0 ? (
        <Notice tone="warn" title={text.overlaps}>
          <ul className="m-0 list-none p-0">
            {overlaps.map((heritage, index) => (
              <li key={`${heritage.code}-${heritage.zone}`}>
                {describeHeritage(heritage)} · {text.zones[heritage.zone]}
                <KoreanName heritage={heritage} />
                {isFirstOfCode(overlaps, index) ? <HeritageRelationLink code={heritage.code} name={heritage.name} /> : null}
              </li>
            ))}
          </ul>
        </Notice>
      ) : null}

      <div>
        <DataStatusChip status={cell.analysis.data_status} />
        <dl className="m-0 mt-1 grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-2 text-[13px]">
          <dt className="text-ink-2">{text.id}</dt>
          <dd className="m-0 tabular-nums">
            <span className="break-all">{cell.cell_id}</span>
            {/* 다른 격자를 고르면 앞 격자의 복사 알림이 남지 않게 새로 만든다. */}
            <CellIdActions key={cell.cell_id} cellId={cell.cell_id}>
              {/* 근거를 모두 펼쳐도 스크롤하지 않고 누를 수 있게 여기에 둔다. */}
              <Button onClick={onClear}>{text.clear}</Button>
            </CellIdActions>
          </dd>
          <dt className="text-ink-2">{text.center}</dt>
          <dd className="m-0 tabular-nums">{text.coordinates(lat, lng)}</dd>
        </dl>
      </div>

      <MetricBlock
        metric="risk"
        heading={names.risk}
        value={cell.risk}
        meaning={text.meanings.risk}
        tag={hasFarWarning(cell) ? <LimitedEvidenceTag /> : null}
      >
        <p className="m-0 mt-1 text-[13px]">{text.environmentOnly(...environment)}</p>
      </MetricBlock>
      <MetricBlock metric="confidence" heading={names.confidence} value={cell.confidence} meaning={text.meanings.confidence} />
      <MetricBlock metric="uncertainty" heading={names.uncertainty} value={cell.uncertainty} meaning={text.meanings.uncertainty} />

      {cell.warnings.length > 0 ? (
        <Notice tone="warn">
          {cell.warnings.map((warning) => (
            <p key={warning.code} className="m-0">
              {warning.message}
            </p>
          ))}
          <p className="m-0 mt-1 font-medium">{text.environmentIn(...environment)}</p>
        </Notice>
      ) : null}

      <DominantType cell={cell} />
      {overlaps.length === 0 ? <Nearest cell={cell} /> : null}

      {englishNames ? <p className="m-0 text-[13px] text-ink-2">{ENGLISH_NOTES.names}</p> : null}
      <p className="m-0 text-[13px] text-ink-2">{text.gridNote}</p>
      <Evidence cell={cell} />
    </div>
  );
}

export function CellPanel({ open, explicit, onClose, onClear }: CellPanelProps) {
  const selection = useMapStore((state) => state.selection);

  return (
    <SidePanel id="cell" side="right" title={text.title} open={open} explicit={explicit} onClose={onClose}>
      {selection.status === "loading" ? <p className="m-0 text-ink-2">{text.loading}</p> : null}
      {selection.status === "notice" ? <Notice tone="info">{selection.message}</Notice> : null}
      {selection.status === "error" ? (
        <Notice tone="warn" title={text.loadFailed}>
          {selection.message !== text.loadFailed ? <p className="m-0">{selection.message}</p> : null}
          <Button className="mt-2" onClick={() => void retrySelection()}>
            {text.retry}
          </Button>
        </Notice>
      ) : null}
      {selection.status === "ready" ? <CellSummary cell={selection.cell} onClear={onClear} /> : null}
      {/* 격자를 골랐으면 "선택 해제"는 격자 ID 아래에 있다. */}
      {selection.status !== "none" && selection.status !== "ready" ? (
        <Button className="mt-3" onClick={onClear}>
          {text.clear}
        </Button>
      ) : null}
    </SidePanel>
  );
}
