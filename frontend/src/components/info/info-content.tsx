/**
 * "정보" 패널의 내용: 접고 펴는 다섯 묶음. 펴고 접은 상태는 `lib/info/store.ts`가 갖는다.
 * 주소 자료의 요약은 "한계점"이나 "자료 출처"를 처음 펼 때 한 번 받는다.
 */
import { useEffect, useLayoutEffect, useRef, type ReactNode, type RefObject } from "react";
import { Disclosure } from "@/components/ui";
import { requestAddressSummary } from "@/lib/info/address-load";
import { infoMessages } from "@/lib/info/messages";
import { INFO_GROUPS, useInfoStore, type InfoGroup } from "@/lib/info/store";
import { DEFAULT_BASEMAP_STYLE_URL } from "@/lib/map/basemap-style";
import { useMapStore } from "@/lib/store";
import { CautionsGroup } from "./cautions-group";
import { GuideGroup } from "./guide-group";
import { LimitsGroup } from "./limits-group";
import { MapGroup } from "./map-group";
import { SourcesGroup } from "./sources-group";

/**
 * 다섯 묶음의 제목이 스크롤하지 않아도 보이게, 아직 아래에 있는 제목은 패널 바닥에 쌓아 둔다.
 * 묶음 상자를 `display: contents`로 없애 제목이 패널 전체를 기준으로 붙게 하고, 상자의 윗선은 제목(34px)으로 옮긴다.
 * 아래 위치는 패널 안쪽 여백(12px)만큼 내린다(내리지 않으면 바닥에 틈이 남아 글이 비친다).
 * 낮은 화면(560px 미만)에서는 쌓지 않는다. 안의 링크와 단추는 쌓인 제목에 가리지 않게 아래 여백을 둔다.
 */
const STACKED_TITLES = [
  "[&>div]:contents",
  "[&>div>h3]:h-[34px] [&>div>h3]:border-t [&>div>h3]:border-line [&>div>h3]:bg-surface",
  "[&>div:first-child>h3]:border-t-0",
  "[@media(min-height:560px)]:[&>div:not(:first-child)>h3]:sticky",
  "[@media(min-height:560px)]:[&>div:not(:first-child)>h3]:z-10",
  "[&>div:nth-child(2)>h3]:bottom-[90px] [&>div:nth-child(3)>h3]:bottom-[56px]",
  "[&>div:nth-child(4)>h3]:bottom-[22px] [&>div:nth-child(5)>h3]:-bottom-3",
  "[&_[role=group]_a]:scroll-mb-36 [&_[role=group]_button]:scroll-mb-36",
].join(" ");

/** 위로 올린 제목 위에 두는 여백(px) */
const HEADING_GAP = 8;
/** 묶음을 편 뒤 이만큼(px)도 보이지 않으면 그 제목을 위로 올린다. */
const MIN_SHOWN = 100;

function scrollArea(element: HTMLElement): HTMLElement | null {
  let area = element.parentElement;
  while (area && !/auto|scroll/.test(getComputedStyle(area).overflowY)) area = area.parentElement;
  return area;
}

/** 패널 안에서만 스크롤해 `top`(화면 좌표)을 위에 둔다. `scrollIntoView`와 달리 바깥 화면은 옮기지 않는다. */
function scrollPanelTo(element: HTMLElement, top: number): void {
  const area = scrollArea(element);
  if (area) area.scrollTop += top - area.getBoundingClientRect().top - HEADING_GAP;
}

/** 묶음의 제목 단추와 내용. 바닥에 쌓인 제목의 상자는 붙은 자리를 알려 주므로, 제자리는 내용의 위치로 잰다. */
function groupParts(root: HTMLElement | null, group: InfoGroup) {
  const button = root?.querySelector<HTMLElement>(`#info-${group}-title`);
  const content = root?.querySelector<HTMLElement>(`#info-${group}-content`);
  const heading = button?.parentElement;
  if (!button || !content || !heading) return null;
  return { button, content, heading, titleTop: () => content.getBoundingClientRect().top - heading.offsetHeight };
}

/**
 * 제목을 눌러 편 묶음의 내용이 보이지 않으면(바닥에 쌓인 제목을 누른 경우) 그 제목을 위로 올린다.
 * 돌려주는 함수에 방금 편 묶음을 알려 준다.
 */
function useShowOpened(root: RefObject<HTMLDivElement | null>, groups: Readonly<Record<InfoGroup, boolean>>) {
  const opened = useRef<InfoGroup | null>(null);

  useLayoutEffect(() => {
    const group = opened.current;
    opened.current = null;
    const parts = group ? groupParts(root.current, group) : null;
    const area = parts ? scrollArea(parts.button) : null;
    if (!group || !parts || !area) return;
    // 이 묶음 뒤의 제목들이 바닥에 쌓여 가리는 높이
    const covered = (INFO_GROUPS.length - 1 - INFO_GROUPS.indexOf(group)) * parts.heading.offsetHeight;
    const box = parts.content.getBoundingClientRect();
    if (box.top + Math.min(box.height, MIN_SHOWN) > area.getBoundingClientRect().bottom - covered) {
      scrollPanelTo(parts.button, parts.titleTop());
    }
  }, [groups, root]);

  return (group: InfoGroup) => {
    opened.current = group;
  };
}

export function InfoContent({ styleUrl }: { styleUrl: string }) {
  const rootRef = useRef<HTMLDivElement>(null);
  const groups = useInfoStore((state) => state.open);
  const setOpen = useInfoStore((state) => state.setOpen);
  const meta = useMapStore((state) => (state.metaState.status === "ready" ? state.metaState.meta : null));
  const basemapNone = useMapStore((state) => state.basemap === "none");
  const showOpened = useShowOpened(rootRef, groups);

  const wantsAddress = groups.limits || groups.sources;
  useEffect(() => {
    if (wantsAddress) requestAddressSummary();
  }, [wantsAddress]);

  const bodies: Record<InfoGroup, ReactNode> = {
    guide: <GuideGroup />,
    cautions: <CautionsGroup customBasemap={styleUrl !== DEFAULT_BASEMAP_STYLE_URL} />,
    limits: <LimitsGroup meta={meta} />,
    map: <MapGroup meta={meta} styleUrl={styleUrl} />,
    sources: <SourcesGroup meta={meta} styleUrl={styleUrl} basemapNone={basemapNone} />,
  };

  return (
    <div ref={rootRef} className={STACKED_TITLES}>
      {INFO_GROUPS.map((group) => (
        <Disclosure
          key={group}
          id={`info-${group}`}
          title={<span className="font-semibold">{infoMessages.groups[group]}</span>}
          headingLevel={3}
          open={groups[group]}
          onToggle={(value) => {
            if (value) showOpened(group);
            setOpen(group, value);
          }}
        >
          {bodies[group]}
        </Disclosure>
      ))}
    </div>
  );
}
