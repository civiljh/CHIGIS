/** 화면에 적는 사실과 잰 값의 문장. 자료에 없는 값(`null`)은 적지 않는다. */
import type { GraphEntity, GraphHeritage } from "@/lib/api/graph";
import { formatArea, formatCount, formatDistance } from "@/lib/format";
import { graphMessages as text } from "./messages";
import type { SpatialLink } from "./neighbors";

const present = (values: readonly (string | null)[]): string[] => values.filter((value) => value !== null);

export function heritageFacts(site: GraphHeritage): string[] {
  return present([
    text.kinds.heritage,
    site.designation,
    site.type === null ? null : text.types[site.type],
    site.era ?? text.facts.noEra,
  ]);
}

function entityDetails(entity: GraphEntity): (string | null)[] {
  if (entity.kind === "person") {
    const reign = entity.reign_start === null ? null : text.facts.reign(text.facts.year(entity.reign_start));
    return [entity.dynasty, entity.role, reign];
  }
  if (entity.kind === "temple") {
    const where = entity.in_gyeongju === null ? null : entity.in_gyeongju ? text.facts.inGyeongju : text.facts.outsideGyeongju;
    return [where, entity.place];
  }
  return [entity.category];
}

export function entityFacts(entity: GraphEntity): string[] {
  return present([text.kinds[entity.kind], ...entityDetails(entity)]);
}

/** 1m에 못 미치게 떨어진 것은 맞닿은 것으로 적는다. */
const isTouching = (distance: number): boolean => Math.round(distance) === 0;

/** 이웃 유산의 줄에 적는 잰 값. 관계가 둘이면 둘 다 적는다. */
export function measureOf(link: SpatialLink): string {
  const distance = link.distance;
  return present([
    link.same ? text.diagram.sameShape : null,
    link.overlapArea === null ? null : text.diagram.overlap(formatArea(link.overlapArea)),
    link.within ? text.diagram.within : null,
    link.contains ? text.diagram.contains : null,
    distance === null ? null : isTouching(distance) ? text.diagram.touching : formatDistance(distance),
  ]).join(" · ");
}

/** 이름이 나온 횟수. 유산 이름에만 나오면 횟수를 적지 않는다. */
export function appearanceOf(count: number): string {
  return count === 0 ? text.diagram.nameOnly : text.diagram.times(formatCount(count));
}

/** 길의 한 단계를 잇는 도형 관계의 문장. `link`는 `from`에서 본 모양이다. */
export function spatialSentence(link: SpatialLink, from: string, to: string): string {
  if (link.same) return text.path.sameShape;
  if (link.within) return text.path.inside(to, from);
  if (link.contains) return text.path.inside(from, to);
  if (link.overlapArea !== null) return text.path.overlap;
  const distance = link.distance ?? 0;
  return isTouching(distance) ? text.path.touching : text.path.apart(formatDistance(distance));
}
