import { viewName } from "@/components/analysis-controls";
import { Button } from "@/components/button";
import { DataStatusChip } from "@/components/data-status";
import { useServerStatus, type ServerStatusView } from "@/hooks/use-server-status";
import { viewSpecOf } from "@/lib/analysis-view";
import { formatLngLat } from "@/lib/coords";
import { formatDate } from "@/lib/format";
import { messages } from "@/lib/messages";
import { classOf, metricOf } from "@/lib/metrics";
import { formatScale } from "@/lib/scale";
import { useMapStore, type MapState } from "@/lib/store";

const SEGMENT = "flex h-full items-center whitespace-nowrap border-l border-line px-3 first:border-l-0";
const NUMBER = "tabular-nums";
const EMPTY = "—";

/** 마우스 위치. 마우스가 지도 밖이면 지도 중심을 "중심"으로 보여 준다. 마우스 이동은 이 조각만 다시 그린다. */
export function CoordinateReadout() {
  const pointer = useMapStore((state) => state.pointer);
  const viewport = useMapStore((state) => state.viewport);

  const point = pointer ?? viewport;
  const label = pointer ? messages.status.pointerLabel : messages.status.centerLabel;
  const text = point ? formatLngLat(point) : { lng: EMPTY, lat: EMPTY };

  return (
    // 좁은 화면에서 서버 상태 글자가 길면 위도를 둘째 줄로 내린다. 잘려서 겹치지 않게 한다.
    <div className={`${SEGMENT} min-w-0 gap-2 max-sm:flex-wrap max-sm:content-center max-sm:gap-y-0 max-sm:leading-[13px]`}>
      <span>{label}</span>{" "}
      <span className={NUMBER}>
        {messages.status.lng} {text.lng}
      </span>{" "}
      <span className={NUMBER}>
        {messages.status.lat} {text.lat}
      </span>
    </div>
  );
}

export function ScaleReadout() {
  const viewport = useMapStore((state) => state.viewport);
  const scale = viewport ? formatScale(viewport.lat, viewport.zoom) : EMPTY;

  return (
    <div className={`${SEGMENT} gap-2 max-sm:hidden`}>
      <span>{messages.status.scaleLabel}</span>{" "}
      <span className={NUMBER}>{scale}</span>
    </div>
  );
}

function CrsReadout() {
  return <div className={`${SEGMENT} max-xl:hidden`}>{messages.status.crs}</div>;
}

/** 마우스 아래 격자의 값과 등급. 지금 보는 지표를 따른다. */
function hoverText({ metaState, hover, viewKind, heritageType }: MapState): string | null {
  const spec = viewSpecOf({ kind: viewKind, heritageType });
  if (metaState.status !== "ready" || !hover || !spec) return null;
  const { meta } = metaState;
  const item = classOf(hover.value, metricOf(meta, spec.metric).classes);
  return messages.status.hover(viewName(viewKind, heritageType, meta), hover.value, item.label);
}

export function HoverReadout() {
  const text = useMapStore(hoverText);
  if (!text) return null;
  return <div className={`${SEGMENT} font-medium text-ink max-sm:hidden`}>{text}</div>;
}

/** 분석 ID와 만든 날짜, 자료 상태. 좁은 화면에서는 지도 위의 자료 상태 표시가 대신한다. */
export function AnalysisReadout() {
  const analysis = useMapStore((state) => (state.metaState.status === "ready" ? state.metaState.meta.analysis : null));
  if (!analysis) return null;
  return (
    <div className={`${SEGMENT} gap-2 max-lg:hidden`}>
      <DataStatusChip status={analysis.data_status} className="!text-xs !leading-4" />
      <span className={NUMBER}>
        {messages.status.analysisId(analysis.analysis_id, formatDate(analysis.created_at))}
      </span>
    </div>
  );
}

function serverText(status: ServerStatusView): string {
  switch (status.kind) {
    case "checking":
      return messages.status.server.checking;
    case "waiting":
      return messages.status.server.waiting;
    case "unreachable":
      return messages.status.server.unreachable;
    case "no-data":
      return messages.status.server.noData;
    case "ready":
      return messages.status.server.ready;
  }
}

/** 서버 연결과 분석 데이터 준비 여부를 글자로 알린다. 연결이 안 될 때만 다시 확인 버튼을 준다. */
export function ServerStatusReadout() {
  const { status, recheck } = useServerStatus();

  return (
    // 켜지는 중이라는 긴 글자는 좁은 화면에서 두 줄로 내린다. 좌표를 밀어내지 않게 한다.
    <div
      role="status"
      className={`${SEGMENT} ml-auto gap-2${status.kind === "waiting" ? " max-sm:whitespace-normal max-sm:leading-[13px] max-sm:break-keep" : ""}`}
    >
      <span className={status.kind === "unreachable" ? "font-medium text-warn-ink" : undefined}>
        {serverText(status)}
      </span>{" "}
      {status.kind === "unreachable" ? (
        <Button onClick={recheck} className="!h-6 !px-2 !text-xs focus-visible:!-outline-offset-2">
          {messages.status.server.recheck}
        </Button>
      ) : null}
    </div>
  );
}

export function StatusBar() {
  return (
    <footer
      aria-label={messages.status.label}
      className="flex h-7 shrink-0 items-center overflow-hidden border-t border-line bg-surface-2 text-xs text-ink-2"
    >
      <CoordinateReadout />
      <ScaleReadout />
      <HoverReadout />
      <CrsReadout />
      <AnalysisReadout />
      <ServerStatusReadout />
    </footer>
  );
}
