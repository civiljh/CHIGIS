/** 신뢰도 감점을 빼 나가는 과정. 감점과 점수는 0.1 단위라 정수(0.1점 단위)로 계산한다. */
import type { Deduction } from "@/lib/api";

export interface DeductionStep {
  key: string;
  label: string;
  points: number;
  /** 이 감점까지 뺀 점수. 감점의 합이 점수와 어긋나면 `null` */
  remaining: number | null;
}

export interface DeductionGroup {
  scope: Deduction["scope"];
  steps: DeductionStep[];
}

export interface DeductionBreakdown {
  /** 감점의 합이 `100 − 점수`와 같은지 */
  consistent: boolean;
  /** 시 전체, 격자 순. 묶음 안에서는 큰 감점부터. 감점이 없는 묶음은 뺀다. */
  groups: DeductionGroup[];
  /** 감점이 0인 항목 */
  unused: Deduction[];
}

const SCOPES = ["city", "cell"] as const;
const tenths = (value: number): number => Math.round(value * 10);

export function deductionBreakdown(score: number, deductions: readonly Deduction[]): DeductionBreakdown {
  const consistent = deductions.reduce((sum, item) => sum + tenths(item.points), 0) === tenths(100 - score);
  let left = 1000;
  const groups = SCOPES.map((scope) => ({
    scope,
    steps: deductions
      .filter((item) => item.scope === scope && tenths(item.points) !== 0)
      .sort((a, b) => tenths(b.points) - tenths(a.points))
      .map(({ key, label, points }) => {
        left -= tenths(points);
        return { key, label, points, remaining: consistent ? left / 10 : null };
      }),
  })).filter((group) => group.steps.length > 0);
  return { consistent, groups, unused: deductions.filter((item) => tenths(item.points) === 0) };
}
