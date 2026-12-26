/** 이름의 일부로 찾는다. 앞뒤 공백, 띄어쓰기, 대소문자를 무시하고 NFC로 맞춘다. 영어 이름과 원래 한국어 이름을 모두 본다. */
import { currentLanguage } from "@/lib/i18n/language";
import type { NodeKind, NodeRef } from "./model";

export type SearchKind = "all" | NodeKind;

const fold = (value: string): string => value.normalize("NFC").replace(/\s+/g, "").toLowerCase();

/** 앞에서부터 맞는 것 먼저, 그다음 이름순, ID 순 */
export function searchNodes(nodes: readonly NodeRef[], query: string, kind: SearchKind): NodeRef[] {
  const wanted = fold(query);
  const language = currentLanguage();
  return nodes
    .filter((node) => kind === "all" || node.kind === kind)
    .map((node) => ({ node, names: [node.name, ...(node.nameKo === undefined ? [] : [node.nameKo])].map(fold) }))
    .filter(({ names }) => names.some((name) => name.includes(wanted)))
    .map(({ node, names }) => ({ node, starts: names.some((name) => name.startsWith(wanted)) }))
    .sort(
      (a, b) =>
        Number(b.starts) - Number(a.starts) ||
        a.node.name.localeCompare(b.node.name, language) ||
        (a.node.id < b.node.id ? -1 : a.node.id > b.node.id ? 1 : 0),
    )
    .map(({ node }) => node);
}
