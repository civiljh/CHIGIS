/** 관계 그림에 놓을 것: 왼쪽 이름, 오른쪽 유산, 선의 모양, 옅은 선. 목록의 순서는 이웃 순서다. */
import { appearanceOf, measureOf } from "./describe";
import { nodeOf, type GraphIndex, type NodeRef } from "./model";
import {
  companionsOfEntity,
  faintLinks,
  heritageOfEntity,
  namesOfHeritage,
  spatialNeighbors,
  type FaintLink,
  type SpatialNeighbor,
} from "./neighbors";

/** 가운데 고른 항목과의 선: 글(실선), 겹침·안(굵은 실선), 500m 안(점선) */
export type LineKind = "text" | "shared" | "near";

export interface DiagramRow {
  node: NodeRef;
  line: LineKind;
  /** 오른쪽 줄에만 적는다. */
  measure: string | null;
}

export interface Diagram {
  left: readonly DiagramRow[];
  right: readonly DiagramRow[];
  faint: readonly FaintLink[];
  /** 안에 있음·품고 있음을 적은 줄이 있다 */
  hasContainment: boolean;
}

const lineOf = ({ link }: SpatialNeighbor): LineKind => (link.distance === null ? "shared" : "near");

const textRow = (index: GraphIndex, id: string): DiagramRow => ({
  node: nodeOf(index, id)!,
  line: "text",
  measure: null,
});

export function diagramOf(index: GraphIndex, center: NodeRef): Diagram {
  if (center.kind === "heritage") {
    const names = namesOfHeritage(index, center.id).map((item) => item.id);
    const neighbors = spatialNeighbors(index, center.id);
    return {
      left: names.map((id) => textRow(index, id)),
      right: neighbors.map((neighbor) => ({
        node: nodeOf(index, neighbor.code)!,
        line: lineOf(neighbor),
        measure: measureOf(neighbor.link),
      })),
      faint: faintLinks(
        index,
        names,
        neighbors.map((neighbor) => neighbor.code),
      ),
      hasContainment: neighbors.some((neighbor) => neighbor.link.within || neighbor.link.contains),
    };
  }
  const companions = companionsOfEntity(index, center.id).map((item) => item.id);
  const sites = heritageOfEntity(index, center.id);
  return {
    left: companions.map((id) => textRow(index, id)),
    right: sites.map((site) => ({ node: nodeOf(index, site.id)!, line: "text", measure: appearanceOf(site.count) })),
    faint: faintLinks(
      index,
      companions,
      sites.map((site) => site.id),
    ),
    hasContainment: false,
  };
}
