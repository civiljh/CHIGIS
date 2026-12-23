import { FactorItem } from "./factor-item";
import { PlainScore } from "./meter";
import { ExternalLink, ScoreBar } from "@/components/ui";
import type {
  CellComponent,
  EnvironmentComponent,
  LevelClass,
  ProximityComponent,
  RuleComponent,
} from "@/lib/api";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";
import { nearestText } from "@/lib/cell-evidence/sentences";
import { formatMeasure } from "@/lib/format";
import { classOf } from "@/lib/metrics";

/** 환경 유사도의 점수는 위험도와 같은 0–100 순위라 위험도의 색 단계로 그린다. */
function EnvironmentBlock({ component, riskClasses }: { component: EnvironmentComponent; riskClasses: readonly LevelClass[] }) {
  return (
    <div>
      <ScoreBar
        metric="risk"
        level={classOf(component.score, riskClasses).level}
        score={component.score}
        label={component.name}
      />
      <ul className="m-0 mt-2 list-none space-y-2 p-0">
        {component.factors.map((factor) => (
          <FactorItem key={factor.feature} factor={factor} />
        ))}
      </ul>
    </div>
  );
}

function ProximityBlock({ component, farNote }: { component: ProximityComponent; farNote: string | null }) {
  return (
    <div>
      <PlainScore label={component.name} score={component.score} />
      <p className="m-0 mt-1">{nearestText(component.nearest_site_m)}</p>
      {farNote !== null ? (
        <p className="m-0 mt-1 rounded-[3px] bg-warn-soft px-2 py-1 text-[13px] text-warn-ink">{farNote}</p>
      ) : null}
    </div>
  );
}

/** 입지 규칙의 등급은 위험도의 5단계와 다른 것이라 색을 칠하지 않는다. */
function RuleBlock({ component }: { component: RuleComponent }) {
  const messages = evidenceMessages.rule;
  return (
    <div>
      <PlainScore label={component.name} score={component.score} />
      <ul data-rule-grades className="m-0 mt-2 list-none p-0">
        {component.grades.map((grade) => (
          <li key={grade.feature} className="flex items-baseline justify-between gap-2">
            <span className="min-w-0">
              {grade.name} <span className="tabular-nums">{formatMeasure(grade.value, grade.unit)}</span>
            </span>{" "}
            <span className="whitespace-nowrap">{messages.grade(grade.grade)}</span>
          </li>
        ))}
      </ul>
      <p className="m-0 mt-1 text-[13px] text-ink-2">{messages.hint}</p>
      <p className="m-0 text-[13px]">
        {messages.source} <ExternalLink href={component.source.url}>{component.source.title}</ExternalLink>
      </p>
      <p className="m-0 mt-1 text-[13px]">{messages.caveat}</p>
    </div>
  );
}

export interface ComponentBlockProps {
  component: CellComponent;
  /** 알려진 유산에서 먼 격자의 안내. 먼 격자가 아니면 `null` */
  farNote: string | null;
  riskClasses: readonly LevelClass[];
}

export function ComponentBlock({ component, farNote, riskClasses }: ComponentBlockProps) {
  switch (component.key) {
    case "environment":
      return <EnvironmentBlock component={component} riskClasses={riskClasses} />;
    case "proximity":
      return <ProximityBlock component={component} farNote={farNote} />;
    case "rule":
      return <RuleBlock component={component} />;
  }
}
