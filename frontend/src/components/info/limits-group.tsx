import { ExternalLink } from "@/components/ui";
import { EmbeddingComparisonSection } from "@/components/validation/embedding-comparison";
import { ModelComparisonSection } from "@/components/validation/model-comparison";
import { ValidationSummary } from "@/components/validation/validation-summary";
import type { Meta } from "@/lib/api";
import { formatDistance } from "@/lib/format";
import { useHistoryStore } from "@/lib/histmap/store";
import { infoMessages } from "@/lib/info/messages";
import { messages } from "@/lib/messages";
import { AddressPlaceItem } from "./address-info";
import { InfoItem } from "./info-item";

/** 분석에 넣지 못한 입력의 이름. 까닭은 자료 품질 화면에 있다. */
function MissingInputs({ inputs }: { inputs: Meta["missing_inputs"] }) {
  const text = infoMessages.limits;
  return (
    <InfoItem title={text.missingHeading}>
      <p className="m-0">{text.missing(inputs.map((input) => input.name).join(", "))}</p>
      <p className="m-0 mt-1">
        <ExternalLink href="/quality/">{text.missingWhy}</ExternalLink>
      </p>
    </InfoItem>
  );
}

function HistoryPosition() {
  const load = useHistoryStore((state) => state.load);
  if (load.status !== "ready") return null;
  const { median_m, max_m } = load.map.position_check;
  return (
    <InfoItem title={infoMessages.limits.historyHeading}>
      <p className="m-0">{infoMessages.limits.history(formatDistance(median_m), formatDistance(max_m))}</p>
    </InfoItem>
  );
}

/** "한계점": 분석 결과의 한계, 넣지 못한 자료, 검증, 다른 방법으로 바꿔 본 결과, 과거 지도와 주소의 위치 오차 */
export function LimitsGroup({ meta }: { meta: Meta | null }) {
  return (
    <>
      {meta ? null : <p className="m-0 text-ink-2">{infoMessages.limits.waitingForMeta}</p>}
      {meta ? (
        <InfoItem title={messages.info.analysisLimits.heading}>
          <ul className="m-0 list-disc space-y-1 pl-5">
            {meta.limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </InfoItem>
      ) : null}
      {meta && meta.missing_inputs.length > 0 ? <MissingInputs inputs={meta.missing_inputs} /> : null}
      {meta ? <ValidationSummary validation={meta.validation} level={4} /> : null}
      {meta ? <ModelComparisonSection comparison={meta.model_comparison} level={4} /> : null}
      {meta ? <EmbeddingComparisonSection analysisId={meta.analysis.analysis_id} level={4} /> : null}
      <HistoryPosition />
      <AddressPlaceItem />
    </>
  );
}
