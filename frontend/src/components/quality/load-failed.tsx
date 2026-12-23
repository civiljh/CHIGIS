import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import type { ApiError } from "@/lib/api";
import { qualityMessages as text } from "@/lib/quality/messages.ko";

interface LoadFailedProps {
  title: string;
  error: ApiError | null;
  retryName: string;
  onRetry: () => void;
}

/** 분석 결과가 아직 없는 것(`data_not_ready`)은 고장이 아니므로 서버의 안내만 보인다. */
export function LoadFailed({ title, error, retryName, onRetry }: LoadFailedProps) {
  const notReady = error?.code === "data_not_ready";
  return (
    <div className="mt-2">
      <Notice tone={notReady ? "info" : "warn"} title={notReady ? undefined : title}>
        <p className="m-0">{error?.message ?? text.unexpected}</p>
        <Button className="mt-2 print:hidden" aria-label={retryName} onClick={onRetry}>
          {text.retry}
        </Button>
      </Notice>
    </div>
  );
}
