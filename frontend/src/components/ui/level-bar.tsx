import { useId } from "react";
import type { ClassShare, MetricKey } from "@/lib/api";
import { formatPercent } from "@/lib/format";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { PRINT_COLORS, levelFill } from "./fill";
import { LevelSwatch } from "./level-swatch";

export interface LevelBarProps {
  metric: MetricKey;
  /** 등급 다섯 개의 면적과 비율 */
  shares: readonly ClassShare[];
  label: string;
}

/**
 * 등급별 비율을 쌓은 막대 하나. 막대는 장식이고 이름과 비율은 아래 목록이 글자로 알린다.
 * 조각 사이의 흰 틈은 흑백 인쇄에서도 경계를 보이게 한다.
 */
export function LevelBar({ metric, shares, label }: LevelBarProps) {
  const labelId = useId();
  const language = useLanguage();
  return (
    <div>
      <p id={labelId} className="m-0 mb-1">
        {mixedText(label, language)}
      </p>
      <div data-part="bar" aria-hidden="true" className="flex h-3 gap-0.5 overflow-hidden rounded-[2px] bg-surface">
        {shares
          .filter((share) => share.percent > 0)
          .map((share) => (
            <div
              key={share.level}
              className={`min-w-0.5 ${PRINT_COLORS}`}
              style={{ ...levelFill(metric, share.level), flexGrow: share.percent, flexBasis: 0 }}
            />
          ))}
      </div>
      <ul role="list" aria-labelledby={labelId} className="m-0 mt-1.5 flex list-none flex-wrap gap-x-3 gap-y-0.5 p-0 text-[13px]">
        {shares.map((share) => (
          <li key={share.level} className="flex items-center gap-1">
            <LevelSwatch metric={metric} level={share.level} />
            <span>{mixedText(share.label, language)}</span>{" "}
            <span className="tabular-nums text-ink-2">{formatPercent(share.percent)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
