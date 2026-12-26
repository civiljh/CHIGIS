import { ServerText } from "@/components/zone/server-text";
import type { Meta } from "@/lib/api";
import { qualityMessages as text } from "@/lib/quality/messages";
import type { Loaded } from "@/lib/quality/use-request";
import { LoadFailed } from "./load-failed";

function Inputs({ inputs }: { inputs: Meta["missing_inputs"] }) {
  if (inputs.length === 0) return <p className="m-0 mt-2">{text.missing.none}</p>;
  return (
    <>
      <p className="m-0 mt-1">{text.missing.lead}</p>
      <dl className="m-0 mt-2">
        {inputs.map((input) => (
          <div key={input.key} className="border-t border-line py-1.5 first:border-t-0">
            <dt className="font-medium">
              <ServerText>{input.name}</ServerText>
            </dt>
            <dd className="m-0 text-ink-2">
              <ServerText>{input.reason}</ServerText>
            </dd>
          </div>
        ))}
      </dl>
    </>
  );
}

/** 분석 정보에서 온다. 자료 목록과 따로 받으므로 따로 기다리고 실패한다. */
export function MissingInputs({ meta, onRetry }: { meta: Loaded<Meta>; onRetry: () => void }) {
  if (meta.status === "loading") {
    return (
      <p role="status" className="m-0 mt-2 text-ink-2">
        {text.loading}
      </p>
    );
  }
  if (meta.status === "failed") {
    return <LoadFailed title={text.meta.failed} error={meta.error} retryName={text.meta.retryName} onRetry={onRetry} />;
  }
  return <Inputs inputs={meta.data.missing_inputs} />;
}
