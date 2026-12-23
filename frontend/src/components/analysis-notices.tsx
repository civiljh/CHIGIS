import { Button } from "@/components/button";
import { messages } from "@/lib/messages.ko";
import { useMapStore } from "@/lib/store";

const BOX =
  "pointer-events-auto flex max-w-[640px] flex-wrap items-center gap-x-3 gap-y-2 rounded-[3px] border px-3 py-2 text-[14px] shadow-md";
const WARN = `${BOX} border-warn-ink/40 bg-warn-soft text-warn-ink`;

/** 지도 파일의 일부를 받지 못했을 때 지도 위쪽에 알린다. 알림 영역은 항상 있고 안의 내용만 바뀐다. */
export function TileNotice() {
  const failed = useMapStore((state) => state.tileError);
  const retry = useMapStore((state) => state.retryTiles);

  return (
    <div role="status" className="flex justify-center">
      {failed ? (
        <div className={WARN}>
          <p className="m-0">{messages.analysis.tileError}</p>
          <Button onClick={retry}>{messages.analysis.tileRetry}</Button>
        </div>
      ) : null}
    </div>
  );
}

/** 점무늬나 빗금을 넣지 못하면 색만 보이게 두지 않고 알린다. */
export function PatternNotice() {
  const failed = useMapStore((state) => state.patternError && state.viewKind !== "none");

  return (
    <div role="status" className="flex justify-center">
      {failed ? (
        <div className={WARN}>
          <p className="m-0">{messages.analysis.patternError}</p>
        </div>
      ) : null}
    </div>
  );
}

/** 너무 멀리서 보면 격자가 없다. 지도를 움직여도 결과가 바뀔 때만 다시 그린다. */
export function ZoomNotice() {
  const tooFar = useMapStore((state) => {
    if (state.metaState.status !== "ready" || state.viewKind === "none" || !state.viewport) return false;
    return state.viewport.zoom < state.metaState.meta.layers.grid.min_zoom;
  });

  return (
    <div role="status" className="flex justify-center">
      {tooFar ? (
        <div className={`${BOX} border-line bg-surface text-ink`}>
          <p className="m-0">{messages.analysis.zoomHint}</p>
        </div>
      ) : null}
    </div>
  );
}
