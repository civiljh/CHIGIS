"use client";

import { ExternalLink } from "@/components/ui";
import { ServerText } from "@/components/zone/server-text";
import { showsFeature, useFeature } from "@/lib/features/use-feature";
import { graphPage } from "@/lib/graph/address";
import { graphMessages } from "@/lib/graph/messages";
import { useLanguage } from "@/lib/i18n/language";

/** 한 목록에 같은 유산이 구역 종류마다 거듭 나오면 링크는 처음 한 번만 둔다. */
export const isFirstOfCode = (items: readonly { code: string }[], index: number): boolean =>
  items.findIndex((item) => item.code === items[index]?.code) === index;

/**
 * 그 유산의 관계 화면을 새 탭에서 여는 링크. 관계 자료가 있을 때만 보인다
 * (결과가 깨졌으면 그 화면이 이유를 말하므로 그때도 보인다).
 */
export function HeritageRelationLink({ code, name }: { code: string; name: string }) {
  const state = useFeature("graph");
  useLanguage();
  if (!showsFeature(state)) return null;
  return (
    <span className="block text-[13px] [&_a]:inline-flex [&_a]:min-h-8 [&_a]:items-center">
      <ExternalLink href={graphPage(code)}>
        {/* 목록의 링크마다 이름이 달라야 어느 유산의 링크인지 안다. */}
        <span className="sr-only">
          <ServerText>{name}</ServerText>
        </span>{" "}
        {graphMessages.openLink}
      </ExternalLink>
    </span>
  );
}
