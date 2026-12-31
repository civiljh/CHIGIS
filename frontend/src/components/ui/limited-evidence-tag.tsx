import { PRINT_COLORS } from "./fill";
import { uiMessages } from "./messages";

/**
 * "근거 부족" 표시. 알려진 유산이 가까이 없어(`far_from_known_sites`) 비교할 근거가 적은 곳의 점수 옆에 둔다.
 * 등급이 아니므로 색 칸(`LevelSwatch`)을 쓰지 않고, 색과 함께 글자로 뜻을 전한다.
 * 흑백으로 인쇄해도 읽히게 인쇄할 때는 테두리를 진하게 한다.
 */
export function LimitedEvidenceTag() {
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-[3px] border border-warn-ink/40 bg-warn-soft px-1.5 text-[13px] font-semibold leading-5 text-warn-ink print:border-warn-ink ${PRINT_COLORS}`}
    >
      {uiMessages.limitedEvidence}
    </span>
  );
}
