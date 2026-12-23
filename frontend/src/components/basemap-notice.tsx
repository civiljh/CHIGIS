import { Button } from "@/components/button";
import { messages } from "@/lib/messages.ko";
import { useMapStore } from "@/lib/store";

interface BasemapNoticeProps {
  onRetry: () => void;
}

/**
 * 배경지도를 쓸 수 없을 때 지도 위쪽에 알린다(놓는 자리는 MapView). 알림 영역(role="status")은 항상 있고
 * 안의 내용만 바뀌므로 스크린 리더가 나타나는 문구를 읽는다.
 */
export function BasemapNotice({ onRetry }: BasemapNoticeProps) {
  const phase = useMapStore((state) => state.phase);
  const retrying = useMapStore((state) => state.retrying);
  const retryFailed = useMapStore((state) => state.retryFailed);
  const visible = phase === "fallback";

  return (
    <div role="status" className="flex justify-center">
      {visible ? (
        <div className="pointer-events-auto flex max-w-[640px] flex-wrap items-center gap-x-3 gap-y-2 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-3 py-2 text-[14px] text-warn-ink shadow-md">
          <div className="min-w-0 flex-1 basis-60">
            <p className="m-0">{messages.basemapNotice.text}</p>
            {retryFailed && !retrying ? (
              <p className="m-0 mt-1 font-medium">{messages.basemapNotice.retryFailed}</p>
            ) : null}
          </div>
          <Button variant="primary" onClick={onRetry} disabled={retrying}>
            {retrying ? messages.basemapNotice.retrying : messages.basemapNotice.retry}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
