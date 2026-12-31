"use client";

/**
 * 개발 구역 패널: 구역 목록, 새 구역, 개발 조건, 분석 결과.
 * 지도가 필요한 동작은 함수로 받는다(지도 연결은 쓰는 쪽이 한다).
 */
import { useEffect, useId, useMemo, useRef, useState, type ReactNode, type Ref } from "react";
import { Button } from "@/components/button";
import { CompareZones } from "@/components/compare/compare-zones";
import { ReportLink } from "@/components/report/report-link";
import { Disclosure, InternalLink } from "@/components/ui";
import { readMediaQuery } from "@/hooks/use-media-query";
import { alternativeMessages } from "@/lib/alternatives/messages";
import type { Bounds, LonLat, Meta } from "@/lib/api";
import { formatArea, formatDistance } from "@/lib/format";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { analysisLanguage } from "@/lib/zone/analysis-language";
import { FALLBACK_STUDY_BOUNDS } from "@/lib/zone/coordinates";
import type { DrawingKind } from "@/lib/zone/draw-store";
import { measurePolygon } from "@/lib/zone/geometry";
import { zoneMessages } from "@/lib/zone/messages";
import { MAX_ZONES, type ZoneRecord } from "@/lib/zone/record";
import { reportInputOf } from "@/lib/zone/report-input";
import { isResultCurrent, sameGeometry } from "@/lib/zone/request";
import { useZoneStore, type ZoneResult } from "@/lib/zone/store";
import { ConditionsForm } from "./condition-form";
import { CoordinateFields } from "./coordinate-form";
import { ResultDetails } from "./result-details";
import { ResultSummary } from "./result-summary";
import { ServerLanguage } from "./server-text";
import { ZoneExportOne } from "./zone-export";
import { ZoneImport } from "./zone-import";
import { ZoneList } from "./zone-list";

export type { DrawingKind };

const DRAWING_KINDS: readonly DrawingKind[] = ["polygon", "circle", "freehand"];

export interface ZonePanelProps {
  /** 분석 정보. 아직 받지 못했으면 null(좌표 범위는 기본값을 쓰고 자료 이름은 보이지 않는다) */
  meta: Meta | null;
  onShowOnMap: (bounds: Bounds) => void;
  onOpenCell: (cellId: string) => void;
  /** 지도 중심. 알 수 없으면 null */
  getMapCenter: () => LonLat | null;
  /** 지도에 그리기를 시작한다. 없으면(지도 연결 전) 그리기 버튼을 두지 않는다. */
  onStartDrawing?: ((kind: DrawingKind) => void) | undefined;
  /** 지도에서 선택한 구역의 모양을 고친다. 없으면 버튼을 두지 않는다. */
  onEditShape?: ((zoneId: string) => void) | undefined;
}

/** 분석한 도형과 같으면 서버의 값을, 아니면 화면에서 어림한 값을 보인다. */
function ShapeSizes({ zone, result }: { zone: ZoneRecord; result: ZoneResult | undefined }) {
  const estimate = useMemo(() => measurePolygon(zone.geometry), [zone.geometry]);
  const server = result && sameGeometry(result.request.geometry, zone.geometry) ? result.analysis.zone : null;
  const areaM2 = server ? server.area_m2 : Math.round(estimate.areaM2);
  const perimeterM = server ? server.perimeter_m : estimate.perimeterM;
  return (
    <p className="m-0 mt-1 flex flex-wrap items-baseline gap-x-3">
      <span className="tabular-nums">
        {zoneMessages.shape.area} {formatArea(areaM2)}
      </span>
      <span className="tabular-nums">
        {zoneMessages.shape.perimeter} {formatDistance(perimeterM)}
      </span>
      <span className="text-[13px] text-ink-2">
        {server ? zoneMessages.shape.analysisValue : zoneMessages.shape.screenValue}
      </span>
    </p>
  );
}

/** 결과의 첫 줄이 패널 안에 이만큼(px)은 보여야 보이는 것으로 친다. */
const VISIBLE_HEAD_PX = 48;

/** 요소의 위쪽이 스크롤 영역에 보이지 않으면 그 자리로 옮긴다. `scrollIntoView`와 달리 바깥 화면은 옮기지 않는다. */
function scrollToStart(element: HTMLElement): void {
  if (element.closest("[hidden]")) return;
  let area = element.parentElement;
  while (area && !/auto|scroll/.test(getComputedStyle(area).overflowY)) area = area.parentElement;
  if (!area) return;
  const view = area.getBoundingClientRect();
  const { top } = element.getBoundingClientRect();
  if (top >= view.top && top <= view.bottom - VISIBLE_HEAD_PX) return;
  const behavior = readMediaQuery("(prefers-reduced-motion: reduce)", false) ? "auto" : "smooth";
  area.scrollTo({ top: area.scrollTop + top - view.top, behavior });
}

/** 오래된 결과는 알리고 흐리게 한다. 흐려도 글자의 명도 대비는 4.5:1 이상이다. */
function ResultRegion({ stale, ref, children }: { stale: boolean; ref: Ref<HTMLElement>; children: ReactNode }) {
  return (
    <section ref={ref} aria-label={zoneMessages.result.region} className="mt-4 border-t-2 border-line pt-3">
      <p
        role="status"
        className={
          stale
            ? "m-0 mb-2 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-3 py-2 font-medium text-warn-ink"
            : "sr-only"
        }
      >
        {stale ? zoneMessages.result.stale : ""}
      </p>
      <div data-stale={stale} className={stale ? "rounded-[3px] bg-surface-2 p-2 opacity-90 grayscale" : undefined}>
        {stale ? <p className="m-0 mb-1 text-[13px] font-semibold">{zoneMessages.result.previousTag}</p> : null}
        {children}
      </div>
    </section>
  );
}

export function ZonePanel({ meta, onShowOnMap, onOpenCell, getMapCenter, onStartDrawing, onEditShape }: ZonePanelProps) {
  // 언어가 바뀌면 패널 전체를 다시 그린다(글은 그릴 때 읽는다).
  const language = useLanguage();
  const selectedTitleId = useId();
  const zones = useZoneStore((state) => state.zones);
  const selectedId = useZoneStore((state) => state.selectedId);
  const results = useZoneStore((state) => state.results);
  const coordinatesOpen = useZoneStore((state) => state.coordinatesOpen);
  const setCoordinatesOpen = useZoneStore((state) => state.setCoordinatesOpen);
  const load = useZoneStore((state) => state.load);
  const analyze = useZoneStore((state) => state.analyze);
  // 문장이 아니라 종류를 담는다. 문장은 그릴 때 지금 언어로 고른다.
  const [announcement, setAnnouncement] = useState<"ready" | "rectangle" | null>(null);
  const selectedHeading = useRef<HTMLHeadingElement>(null);
  const focusSelected = useRef(false);
  const resultRegion = useRef<HTMLElement>(null);
  const revealResult = useRef(false);

  // 정적 내보내기의 첫 그림은 저장한 값을 모르므로, 화면에 붙은 뒤에 읽는다.
  useEffect(() => {
    load();
  }, [load]);

  // 좌표로 만든 뒤에는 입력 칸이 접히므로 새 구역으로 초점을 옮긴다.
  useEffect(() => {
    if (!focusSelected.current) return;
    focusSelected.current = false;
    selectedHeading.current?.focus();
  });

  // 분석을 마치면 결과가 그려진 뒤에 첫머리를 보이게 한다. 초점은 옮기지 않는다.
  useEffect(() => {
    if (!revealResult.current) return;
    revealResult.current = false;
    if (resultRegion.current) scrollToStart(resultRegion.current);
  });

  const zone = zones.find((item) => item.id === selectedId) ?? null;
  const result = zone ? results[zone.id] : undefined;
  const stale = useMemo(
    () => zone !== null && result !== undefined && !isResultCurrent(zone, result.request),
    [zone, result],
  );
  const full = zones.length >= MAX_ZONES;
  const studyBounds = meta?.study_area.bounds ?? FALLBACK_STUDY_BOUNDS;
  // 결과가 없거나 오래됐으면 null이라 링크를 두지 않는다. 이름이나 결과가 바뀌면 이 패널이 다시 그려진다.
  const reportInput = zone ? reportInputOf(zone.id) : null;

  async function runAnalysis(id: string) {
    setAnnouncement(null);
    const before = useZoneStore.getState().results[id];
    await analyze(id);
    if (useZoneStore.getState().results[id] === before) return;
    revealResult.current = true;
    setAnnouncement("ready");
  }

  function onCreated() {
    setCoordinatesOpen(false);
    setAnnouncement("rectangle");
    focusSelected.current = true;
  }

  // 파일에서 더한 뒤에는 고른 첫 구역으로 초점을 옮긴다. 더한 수는 가져오기 쪽이 알린다.
  function onImported() {
    focusSelected.current = true;
  }

  return (
    <div>
      <ZoneList onShowOnMap={onShowOnMap} canDraw={onStartDrawing !== undefined} />
      <CompareZones />
      {zones.length > 0 ? (
        <p className="m-0 mt-2 text-[13px]">
          <InternalLink href="/alternatives/">{alternativeMessages.zoneLink}</InternalLink>
        </p>
      ) : null}

      <section className="mt-4 border-t-2 border-line pt-3">
        <h3 className="m-0 mb-1 text-[14px] font-semibold">{zoneMessages.drawing.heading}</h3>
        {full ? <p className="m-0 mb-2">{zoneMessages.list.full(MAX_ZONES)}</p> : null}
        {onStartDrawing ? (
          <div className="mb-2 flex flex-wrap gap-1">
            {DRAWING_KINDS.map((kind) => (
              <Button key={kind} disabled={full} onClick={() => onStartDrawing(kind)}>
                {zoneMessages.drawing[kind]}
              </Button>
            ))}
          </div>
        ) : null}
        <Disclosure
          id="zone-coordinates"
          title={zoneMessages.coordinates.title}
          open={coordinatesOpen}
          onToggle={setCoordinatesOpen}
        >
          <CoordinateFields bounds={studyBounds} getMapCenter={getMapCenter} full={full} onCreated={onCreated} />
        </Disclosure>
        <ZoneImport bounds={studyBounds} onImported={onImported} />
      </section>

      {zone ? (
        <div role="group" aria-labelledby={selectedTitleId} className="mt-4 border-t-2 border-line pt-3">
          <h3 id={selectedTitleId} ref={selectedHeading} tabIndex={-1} className="m-0 text-[14px] font-semibold">
            {zoneMessages.shape.heading}
          </h3>
          <p className="m-0 mt-1 break-words font-medium">{mixedText(zone.name, language)}</p>
          <ShapeSizes zone={zone} result={result} />
          <div className="mt-2 flex flex-wrap items-center gap-1">
            {onEditShape ? (
              zone.geometry.coordinates.length > 1 ? (
                <p className="m-0 basis-full text-[13px] text-ink-2">{zoneMessages.shape.holes}</p>
              ) : (
                <Button onClick={() => onEditShape(zone.id)}>{zoneMessages.shape.edit}</Button>
              )
            ) : null}
            {/* 구역이 바뀌면 새로 만들어, 앞 구역의 알림이 남지 않게 한다. */}
            <ZoneExportOne key={zone.id} zone={zone} />
          </div>
          <ConditionsForm key={zone.id} zone={zone} onAnalyze={() => void runAnalysis(zone.id)} />
        </div>
      ) : null}

      {zone && result ? (
        <ResultRegion ref={resultRegion} stale={stale}>
          <ServerLanguage value={analysisLanguage(result.analysis)}>
            <ResultSummary analysis={result.analysis} />
          </ServerLanguage>
          {reportInput ? (
            <div className="mt-2">
              {/* 구역이 바뀌면 새로 만들어, 앞 구역의 저장 실패 알림이 남지 않게 한다. */}
              <ReportLink key={zone.id} input={reportInput} />
            </div>
          ) : null}
          <ServerLanguage value={analysisLanguage(result.analysis)}>
            <ResultDetails analysis={result.analysis} meta={meta} onOpenCell={onOpenCell} />
          </ServerLanguage>
        </ResultRegion>
      ) : null}

      <p role="status" className="sr-only">
        {announcement === "ready" ? zoneMessages.result.ready : null}
        {announcement === "rectangle" ? zoneMessages.coordinates.created : null}
      </p>
    </div>
  );
}
