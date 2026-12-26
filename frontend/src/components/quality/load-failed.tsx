import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import { foreignLang } from "@/components/zone/server-text";
import type { ApiError } from "@/lib/api";
import { useLanguage } from "@/lib/i18n/language";
import { qualityMessages as text } from "@/lib/quality/messages";

interface LoadFailedProps {
  title: string;
  error: ApiError | null;
  retryName: string;
  onRetry: () => void;
}

/** 분석 결과가 아직 없는 것(`data_not_ready`)은 고장이 아니므로 서버의 안내만 보인다. */
export function LoadFailed({ title, error, retryName, onRetry }: LoadFailedProps) {
  const language = useLanguage();
  const notReady = error?.code === "data_not_ready";
  // 화면이 만든 통신 오류 문장은 읽을 때의 언어로 온다(ApiError). 서버의 문장은 요청한 언어 그대로다.
  const sentence = error ? error.message : text.unexpected;
  return (
    <div className="mt-2">
      <Notice tone={notReady ? "info" : "warn"} title={notReady ? undefined : title}>
        <p className="m-0" lang={foreignLang(sentence, language)}>
          {sentence}
        </p>
        <Button className="mt-2 print:hidden" aria-label={retryName} onClick={onRetry}>
          {text.retry}
        </Button>
      </Notice>
    </div>
  );
}
