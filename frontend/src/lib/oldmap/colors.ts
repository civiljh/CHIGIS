/**
 * 지도와 범례가 함께 쓰는 색. 색약 검사를 모든 짝에서 통과한 값이라 바꾸지 않는다(지시서의 표).
 * 땅은 불투명하게 칠하므로 범례의 색이 지도에 보이는 색과 같다. 타일의 번호는 문서의 차례이므로
 * 색은 번호가 아니라 ID로 고른다.
 */
import type { ChangeId, ClassId, CoverId } from "@/lib/api/oldmap";

const PADDY = "#d9ac55";
const DRY = "#6f9d00";
const VILLAGE = "#d5419a";
const FOREST = "#007554";
const WASTE = "#a94300";
const WATER = "#4f8cec";

export const CLASS_COLORS: Readonly<Record<ClassId, string>> = {
  paddy: PADDY,
  dry: DRY,
  village: VILLAGE,
  forest: FOREST,
  waste: WASTE,
  sand: WATER,
};

export const COVER_COLORS: Readonly<Record<CoverId, string>> = {
  forest: FOREST,
  cropland: PADDY,
  built: VILLAGE,
  water: WATER,
  other: WASTE,
};

export const UNCHANGED_COLOR = "#c3ccd0";

/** 0 그대로, 1 숲이 됨, 2 시가지가 됨, 3 농경지가 됨, 4 그 밖으로 바뀜 */
export const CHANGE_COLORS: Readonly<Record<ChangeId, string>> = {
  0: UNCHANGED_COLOR,
  1: FOREST,
  2: VILLAGE,
  3: PADDY,
  4: WASTE,
};
