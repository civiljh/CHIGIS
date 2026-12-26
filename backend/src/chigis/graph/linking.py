"""유산의 이름과 설명문에서 대상을 찾아 잇는다. 근거가 없는 관계는 만들지 않는다."""

import unicodedata
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from chigis.graph.dictionary import Dictionary, Entry
from chigis.graph.names import NameFinder, Occurrence
from chigis.graph.result import GraphEntity, GraphMention, GraphOccurrence
from chigis.graph.sources import Site
from chigis.graph.text import sentences


@dataclass(frozen=True)
class Linked:
    entities: list[GraphEntity]  # ID 순
    mentions: list[GraphMention]  # (유산, 대상) 순
    sentences: dict[str, list[str]]  # 유산 코드 → 근거 문장
    ambiguous: Counter[str]  # 가를 수 없어 버린 이름 → 나온 수


def _from_name(
    site: Site, dictionary: Dictionary, finder: NameFinder, ambiguous: Counter[str]
) -> set[str]:
    name = unicodedata.normalize("NFC", site.name)
    listed = dictionary.heritage_names.get(name)
    if listed is not None:  # 규칙으로 찾을 수 없는 이름은 사전에 직접 적혀 있다
        return set(listed)
    found = finder.find(name)
    ambiguous.update(found.ambiguous)
    return {o.entity_id for o in found.occurrences}


def _evidence(number: int, found: Occurrence) -> GraphOccurrence:
    regnal = found.regnal
    return GraphOccurrence(
        sentence=number,
        start=found.start,
        end=found.end,
        regnal_year=None if regnal is None else regnal.regnal_year,
        year=None if regnal is None else regnal.year,
        ok=found.ok,
    )


def _from_text(
    site: Site, finder: NameFinder, ambiguous: Counter[str]
) -> tuple[list[str], dict[str, list[GraphOccurrence]]]:
    """근거 문장과, 대상마다 그 문장 안의 자리."""
    kept: list[str] = []
    places: defaultdict[str, list[GraphOccurrence]] = defaultdict(list)
    for sentence in sentences(site.description):
        found = finder.find(sentence)
        ambiguous.update(found.ambiguous)
        if not found.occurrences:
            continue
        for occurrence in found.occurrences:
            places[occurrence.entity_id].append(_evidence(len(kept), occurrence))
        kept.append(sentence)
    return kept, dict(places)


def _entity(entry: Entry) -> GraphEntity:
    return GraphEntity(
        id=entry.id,
        kind=entry.kind,
        name=entry.name,
        role=entry.role,
        dynasty=entry.dynasty,
        reign_start=entry.reign_start,
        in_gyeongju=entry.in_gyeongju,
        place=entry.place,
        category=entry.category,
    )


def link(sites: Sequence[Site], dictionary: Dictionary) -> Linked:
    finder = NameFinder(dictionary)
    ambiguous: Counter[str] = Counter()
    mentions: list[GraphMention] = []
    evidence_sentences: dict[str, list[str]] = {}
    for site in sorted(sites, key=lambda s: s.code):
        named = _from_name(site, dictionary, finder, ambiguous)
        kept, places = _from_text(site, finder, ambiguous)
        if kept:
            evidence_sentences[site.code] = kept
        for entity in sorted(named | places.keys()):
            via: list[Literal["name", "text"]] = []
            if entity in named:
                via.append("name")
            if entity in places:
                via.append("text")
            mentions.append(
                GraphMention(
                    heritage=site.code,
                    entity=entity,
                    via=via,
                    occurrences=places.get(entity, []),
                )
            )
    used = {m.entity for m in mentions}
    return Linked(
        entities=sorted(
            (_entity(e) for e in dictionary.entities if e.id in used), key=lambda e: e.id
        ),
        mentions=mentions,
        sentences=evidence_sentences,
        ambiguous=ambiguous,
    )
