/**
 * 오차 지도의 다섯 등급(m). 경계값은 위 등급에 속한다. 색은 옅은 것부터 진한 것까지이며 세 지표의 색과
 * 헷갈리지 않고 밝기 차례와 바탕 대비를 확인한 값이라 바꾸지 않는다. 확인 지점의 색도 이 표를 쓴다.
 */
export const GRADE_LIMITS: readonly number[] = [10, 20, 30, 40];
export const GRADE_COLORS = ["#a9bb62", "#8ba044", "#6c822b", "#4f6418", "#344608"] as const;
export type Grade = 0 | 1 | 2 | 3 | 4;
export const GRADES: readonly Grade[] = [0, 1, 2, 3, 4];

export function gradeOf(meters: number): Grade {
  const above = GRADE_LIMITS.findIndex((limit) => meters < limit);
  return (above === -1 ? GRADE_LIMITS.length : above) as Grade;
}

/** 등급의 아래 끝과 위 끝. 첫 등급은 아래가, 마지막 등급은 위가 없다. */
export function gradeRange(grade: Grade): { from: number | null; to: number | null } {
  return { from: GRADE_LIMITS[grade - 1] ?? null, to: GRADE_LIMITS[grade] ?? null };
}
