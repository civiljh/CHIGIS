import type { DataStatus } from "@/lib/api";
import { messages } from "@/lib/messages.ko";
import { useMapStore } from "@/lib/store";

/** 실제 관측·조사 자료로 만든 결과가 아닌 것은 눈에 띄게 적는다. */
const PROMINENT: readonly DataStatus[] = ["simulated", "unknown"];

export function DataStatusChip({ status, className }: { status: DataStatus; className?: string }) {
  const tone = PROMINENT.includes(status)
    ? "border-warn-ink/40 bg-warn-soft font-semibold text-warn-ink"
    : "border-line bg-surface font-medium text-ink-2";
  return (
    <span className={`inline-block whitespace-nowrap rounded-[3px] border px-1.5 text-[13px] leading-5 ${tone} ${className ?? ""}`}>
      {messages.analysis.dataStatus[status]}
    </span>
  );
}

/** 지도 왼쪽 위의 분석 자료 상태. 넓은 화면의 상태 표시줄에 이미 있으면 눈에 띄어야 하는 상태만 여기에도 둔다. */
export function DataStatusBadge() {
  const status = useMapStore((state) =>
    state.metaState.status === "ready" ? state.metaState.meta.analysis.data_status : null,
  );
  if (!status) return null;
  return (
    <div
      data-testid="data-status"
      className={`pointer-events-auto self-start shadow-md ${PROMINENT.includes(status) ? "" : "lg:hidden"}`}
    >
      <DataStatusChip status={status} />
    </div>
  );
}
