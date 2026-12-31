/** 지도 말고 볼 수 있는 화면의 목록. "다른 화면" 메뉴와 "정보 > 더 살펴보기"가 이 순서대로 함께 쓴다. */
import type { FeatureName } from "@/lib/api/features";
import { localized } from "@/lib/i18n/localized";

export interface Screen {
  href: string;
  /** 결과가 있어야 보이는 화면의 기능 이름. null이면 언제나 보인다. */
  feature: FeatureName | null;
  /** 값을 읽는 순간의 언어로 준다. */
  text: { readonly name: string; readonly description: string };
}

type Words = readonly [name: string, description: string];

/** 한 화면이 한 줄이 되게 두 언어의 [이름, 설명]을 받는다. */
const screen = (href: string, feature: FeatureName | null, ko: Words, en: Words): Screen => ({
  href,
  feature,
  text: localized({ name: ko[0], description: ko[1] }, { name: en[0], description: en[1] }),
});

// 화면(src/app/<이름>/page.tsx)이 아직 없는 줄은, 그 화면을 만드는 작업이 결과 파일(검토 업무는 설정)보다 먼저 또는 함께 넣는다.
export const SCREENS: readonly Screen[] = [
  screen("/alternatives/", null, ["개발 대안 비교", "구역과 조건을 묶은 대안을 나란히 봅니다."], ["Compare alternatives", "See groups of zones and their conditions side by side."]),
  screen("/timeline/", "timeline", ["연도별 변화", "그해까지 지정된 유산으로 다시 계산한 지수를 봅니다."], ["Change by year", "See the index recalculated with heritage designated up to each year."]),
  screen("/literature/", "literature", ["문헌 찾기", "논문과 옛 기록에서 근거 문장과 쪽을 찾습니다."], ["Search the literature", "Find supporting sentences and pages in papers and old records."]),
  screen("/graph/", "graph", ["유산의 관계 찾아보기", "인물, 절, 문헌과 유산의 이어짐을 봅니다."], ["Explore heritage connections", "Follow links between heritage, people, temples and texts."]),
  screen("/oldmap/", "oldmap", ["옛 지도에서 읽은 땅 쓰임", "1936년 지도와 지금의 땅을 견줍니다."], ["Land use read from the 1936 map", "Compare the 1936 map with the land today."]),
  screen("/georef/", "georef", ["옛 지도 위치 맞춤 (시험판)", "옛 지도를 맞추는 방법과 오차를 봅니다."], ["Align the old map (trial)", "See the alignment methods and their errors."]),
  screen("/laws/", "laws", ["법령과 규제 구역", "근거 법령이 바뀌었는지와 보존지역 범위를 봅니다."], ["Laws and regulated areas", "See whether the laws have changed and where preservation areas may lie."]),
  screen("/workflow/", "workflow", ["검토 업무", "담당자, 의견, 승인과 기록을 다룹니다."], ["Review work", "Handle assignees, comments, approvals and records."]),
  screen("/runs/", "runs", ["분석 기록", "언제 어떤 자료로 계산했는지 봅니다."], ["Analysis runs", "See when and with what data the index was calculated."]),
  screen("/quality/", null, ["자료 품질과 이용 조건", "자료마다 출처, 검사 결과, 이용 조건을 봅니다."], ["Data quality and terms of use", "See the source, checks and terms of each dataset."]),
];
