import { ConfidenceBreakdown } from "./confidence-breakdown";
import { EvidenceSection } from "./evidence-section";
import { LimitsAndSources } from "./limits-and-sources";
import { MissingInputs } from "./missing-inputs";
import { TerrainList } from "./terrain-list";
import { TypeResults } from "./type-results";
import { Section } from "@/components/ui";
import type { CellDetail, Meta } from "@/lib/api";
import { deductionBreakdown } from "@/lib/cell-evidence/deductions";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";
import { autoOpenType, hasFarWarning } from "@/lib/cell-evidence/sentences";
import { metricOf } from "@/lib/metrics";

export interface CellEvidenceProps {
  cell: CellDetail;
  meta: Meta;
}

/** 고른 격자의 점수가 왜 그렇게 나왔는지, 무엇을 믿을 수 있고 무엇이 빠졌는지. 요약 아래에 놓는다. */
export function CellEvidence({ cell, meta }: CellEvidenceProps) {
  const breakdown = deductionBreakdown(cell.confidence.score, cell.confidence.deductions);
  const deducted = breakdown.groups.reduce((count, group) => count + group.steps.length, 0);
  const missing = cell.missing_inputs.length;

  return (
    <Section heading={evidenceMessages.heading}>
      <EvidenceSection section="types">
        <TypeResults
          types={cell.types}
          far={hasFarWarning(cell)}
          autoOpenKey={autoOpenType(cell)}
          riskClasses={metricOf(meta, "risk").classes}
        />
      </EvidenceSection>
      <EvidenceSection section="confidence" summary={evidenceMessages.confidence.count(deducted)}>
        <ConfidenceBreakdown score={cell.confidence.score} breakdown={breakdown} />
      </EvidenceSection>
      <EvidenceSection section="terrain">
        <TerrainList terrain={cell.terrain} sources={meta.sources} />
      </EvidenceSection>
      <EvidenceSection section="missing" summary={missing > 0 ? evidenceMessages.missing.count(missing) : undefined}>
        <MissingInputs items={cell.missing_inputs} />
      </EvidenceSection>
      <EvidenceSection section="sources">
        <LimitsAndSources cell={cell} sources={meta.sources} />
      </EvidenceSection>
    </Section>
  );
}
