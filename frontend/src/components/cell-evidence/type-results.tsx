import { ComponentBlock } from "./component-blocks";
import { Disclosure, LevelBadge, ScoreBar } from "@/components/ui";
import type { CellType, HeritageTypeKey, LevelClass } from "@/lib/api";
import { evidenceMessages } from "@/lib/cell-evidence/messages";
import { isTypeOpen, useEvidenceOpenStore } from "@/lib/cell-evidence/open-state";
import { basisSentences, farNoteText, usesEnvironment } from "@/lib/cell-evidence/sentences";

interface TypeResultProps {
  type: CellType;
  far: boolean;
  /** 알려진 유산에서 먼 격자에서 처음부터 펼쳐 보이는 유형인가 */
  farAuto: boolean;
  riskClasses: readonly LevelClass[];
}

function TypeResult({ type, far, farAuto, riskClasses }: TypeResultProps) {
  const open = useEvidenceOpenStore((state) => isTypeOpen(state, type.key, farAuto));
  const setType = useEvidenceOpenStore((state) => state.setType);
  const messages = evidenceMessages.types;
  const farNote = far ? farNoteText(usesEnvironment(type)) : null;

  return (
    <li className="border-t border-line py-2 first:border-t-0 first:pt-0">
      <ScoreBar metric="risk" level={type.level} score={type.score} label={type.name} />
      <div className="mt-1 text-[13px]">
        <LevelBadge metric="risk" level={type.level} label={type.label} />
      </div>
      <div>
        <Disclosure
          id={`evidence-type-${type.key}`}
          title={
            <>
              <span className="sr-only">{type.name}</span> {messages.show}
            </>
          }
          open={open}
          onToggle={(next) => setType(type.key, next, { farAuto })}
        >
          <div className="space-y-3">
            <div>
              {basisSentences(type).map((sentence) => (
                <p key={sentence} className="m-0">
                  {sentence}
                </p>
              ))}
            </div>
            {type.components.map((component) => (
              <ComponentBlock key={component.key} component={component} farNote={farNote} riskClasses={riskClasses} />
            ))}
          </div>
        </Disclosure>
      </div>
    </li>
  );
}

export interface TypeResultsProps {
  /** 응답 순서(점수가 높은 순) */
  types: readonly CellType[];
  far: boolean;
  /** 처음부터 펼쳐 보일 유형(`autoOpenType`) */
  autoOpenKey: HeritageTypeKey | null;
  riskClasses: readonly LevelClass[];
}

export function TypeResults({ types, far, autoOpenKey, riskClasses }: TypeResultsProps) {
  return (
    <>
      <p className="m-0 mb-2 text-[13px] text-ink-2">{evidenceMessages.types.overall}</p>
      <ul aria-label={evidenceMessages.types.listLabel} className="m-0 list-none p-0">
        {types.map((type) => (
          <TypeResult key={type.key} type={type} far={far} farAuto={type.key === autoOpenKey} riskClasses={riskClasses} />
        ))}
      </ul>
    </>
  );
}
