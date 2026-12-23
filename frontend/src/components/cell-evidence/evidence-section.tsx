import type { ReactNode } from "react";
import { Disclosure } from "@/components/ui";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";
import { useEvidenceOpenStore, type EvidenceSection as SectionKey } from "@/lib/cell-evidence/open-state";

export interface EvidenceSectionProps {
  section: SectionKey;
  summary?: ReactNode;
  children: ReactNode;
}

/** 접는 항목 하나. 제목은 h4다("점수의 근거"(h3) 아래). */
export function EvidenceSection({ section, summary, children }: EvidenceSectionProps) {
  const open = useEvidenceOpenStore((state) => state.sections[section]);
  const setSection = useEvidenceOpenStore((state) => state.setSection);

  return (
    <Disclosure
      id={`evidence-${section}`}
      title={evidenceMessages.sections[section]}
      summary={summary}
      headingLevel={4}
      open={open}
      onToggle={(next) => setSection(section, next)}
    >
      {children}
    </Disclosure>
  );
}
