"use client";

/**
 * 분석 단추와 진행, 끝난 뒤의 알림, 새 대안 단추. 분석 단추는 늘 자리에 있어 누른 뒤에도 초점이 남는다
 * (보낼 것이 없거나 보내는 중이면 `aria-disabled`).
 */
import { Button } from "@/components/button";
import { foreignLang } from "@/components/zone/server-text";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { failureSentence, type RunOutcome, type RunState } from "@/lib/alternatives/store";
import { useLanguage } from "@/lib/i18n/language";
import { zoneMessages } from "@/lib/zone/messages";

/** 누를 수 없을 때도 초점을 받는 단추의 모양 */
const SOFT_DISABLED = "aria-disabled:cursor-not-allowed aria-disabled:opacity-70";

interface AnalysisBarProps {
  /** 분석 정보를 받기 전이면 null */
  count: number | null;
  run: RunState | null;
  outcome: RunOutcome | null;
  onAnalyze: () => void;
  onStop: () => void;
  onRetry: () => void;
  /** 대안 여섯 개가 차 있으면 true */
  full: boolean;
  adding: boolean;
  onAdd: () => void;
}

export function AnalysisBar(props: AnalysisBarProps) {
  const { count, run, outcome, onAnalyze, onStop, onRetry, full, adding, onAdd } = props;
  const language = useLanguage();
  const idle = run === null;
  const blocked = !idle || count === null || count === 0;

  const status = run
    ? run.index > 0
      ? text.analyze.progress(run.index, run.total)
      : ""
    : outcome?.kind === "done"
      ? [text.analyze.done, ...(outcome.rejected > 0 ? [text.analyze.rejected(outcome.rejected)] : [])].join(" ")
      : outcome?.kind === "stopped"
        ? text.analyze.stopped
        : count === 0
          ? text.analyze.upToDate
          : "";

  return (
    <div className="mt-3 print:hidden">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          data-focus="analyze"
          aria-disabled={blocked || undefined}
          className={SOFT_DISABLED}
          onClick={() => {
            if (!blocked) onAnalyze();
          }}
        >
          {count === null ? zoneMessages.conditions.analyze : text.analyze.button(count)}
        </Button>
        {run ? (
          <Button data-focus="stop" onClick={onStop}>
            {text.analyze.stop}
          </Button>
        ) : null}
        <p role="status" className="m-0 min-w-0 flex-1 basis-52 text-[13px] text-ink-2">
          {status}
        </p>
        <Button
          data-focus="add-alternative"
          aria-disabled={full || undefined}
          aria-expanded={adding}
          className={SOFT_DISABLED}
          onClick={() => {
            if (!full) onAdd();
          }}
        >
          {text.alternative.add}
        </Button>
      </div>
      {full ? <p className="m-0 mt-1 text-[13px] text-ink-2">{text.alternative.full}</p> : null}
      {idle && outcome?.kind === "halted" ? (
        <div role="alert" className="mt-2 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-3 py-2 text-warn-ink">
          <p className="m-0 font-semibold">{text.analyze.halted}</p>
          <p className="m-0" lang={foreignLang(failureSentence(outcome.failure), language)}>
            {failureSentence(outcome.failure)}
          </p>
          {outcome.failure.reason ? (
            <p className="m-0" lang={foreignLang(outcome.failure.reason, language)}>
              {outcome.failure.reason}
            </p>
          ) : null}
          <Button className="mt-1" onClick={onRetry}>
            {text.analyze.retry}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
