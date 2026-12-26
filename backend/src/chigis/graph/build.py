"""입력을 읽어 `GraphDocument`를 만든다. 같은 입력이면 `created_at`과 만든 방법 말고는 같다.

공간 관계는 Shapely로 계산하고, 데이터베이스 주소를 주면 PostGIS로도 계산해 두 결과가 같은지
확인한다. 결과에 적는 값은 확인이 끝난 Shapely의 값이라 데이터베이스 없이 만든 파일과 같다.
"""

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Final

import shapely

from chigis.display import display_measure
from chigis.graph.dictionary import load_dictionary
from chigis.graph.errors import GraphError
from chigis.graph.linking import Linked, link
from chigis.graph.postgis import computed_relations
from chigis.graph.result import (
    GraphAmbiguousName,
    GraphDocument,
    GraphHeritage,
    GraphInputs,
    GraphRelation,
    GraphSpatial,
    GraphSummary,
)
from chigis.graph.sources import Site, load_sources
from chigis.graph.spatial import (
    NEAR_DISTANCE_M,
    Relation,
    first_difference,
    shapely_relations,
)
from chigis.mapdata.screen import to_screen

NOTES: Final = (
    "선은 설명문이나 유산 이름에 그 이름이 나오거나 지정·보호구역이 겹치거나 500m 안에 있다는 "
    "뜻입니다. 역사적 관계·인과·소유·같은 시기를 증명하지 않습니다.",
    "이 관계는 위험도·신뢰도·불확실성 계산에 쓰지 않습니다.",
    "인물·절·문헌은 미리 정한 이름 목록에서만 찾았습니다. 목록은 AI가 만들었고 전문가의 검수를 "
    "받지 않았습니다. 목록에 없는 이름과 누구인지 가를 수 없는 이름은 빠집니다.",
    "재위 연도와 서기가 맞지 않는 곳은 글과 연표 가운데 어느 쪽이 맞는지 판단하지 않은 것입니다.",
    "설명문의 출처는 국가유산청이며 근거 문장만 옮겼습니다.",
    "거리와 넓이는 지정·보호구역 도형에서 EPSG:5179로 잰 값입니다.",
)


def _checked_spatial(
    database_url: str | None,
    sites: Sequence[Site],
    linked: Linked,
    expected: list[Relation],
) -> GraphSpatial:
    if database_url is None:
        return GraphSpatial(
            near_distance_m=NEAR_DISTANCE_M, method="shapely", postgis_version=None, verified=False
        )
    with computed_relations(database_url, sites, linked) as found:
        difference = first_difference(expected, found.relations)
        if difference is not None:
            raise GraphError(f"PostGIS와 Shapely의 공간 관계가 다릅니다. {difference}")
        return GraphSpatial(
            near_distance_m=NEAR_DISTANCE_M,
            method="postgis",
            postgis_version=found.version,
            verified=True,
        )


def _heritage(site: Site) -> GraphHeritage:
    # 지도의 유산 점과 같은 규칙: 지정구역(없으면 보호구역) 안의 점
    point = to_screen(shapely.point_on_surface(site.marker))
    lon, lat = point.coords[0]
    return GraphHeritage(
        code=site.code,
        name=site.name,
        designation=site.designation,
        type=site.type,
        era=site.era,
        lon=lon,
        lat=lat,
        relocated=site.relocated,
    )


def _relation(relation: Relation) -> GraphRelation:
    value = None if relation.value is None else display_measure(relation.value)
    return GraphRelation(a=relation.a, b=relation.b, kind=relation.kind, value=value)


def _summary(sites: Sequence[Site], linked: Linked, relations: list[Relation]) -> GraphSummary:
    codes = {s.code for s in sites}
    mentioned = {m.heritage for m in linked.mentions}
    spatial = {r.a for r in relations} | {r.b for r in relations}
    checks = [o.ok for m in linked.mentions for o in m.occurrences if o.ok is not None]
    return GraphSummary(
        heritage_count=len(sites),
        entity_count=len(linked.entities),
        mention_count=len(linked.mentions),
        relation_count=len(relations),
        ambiguous_names=[
            GraphAmbiguousName(name=name, count=count)
            for name, count in sorted(linked.ambiguous.items())
        ],
        regnal_checked=len(checks),
        regnal_mismatched=checks.count(False),
        heritage_without_mention=len(codes - mentioned),
        heritage_without_relation=len(codes - mentioned - spatial),
    )


def build_document(data_dir: Path, *, database_url: str | None, created_at: date) -> GraphDocument:
    """`data_dir`의 입력으로 결과를 만든다. 파일은 쓰지 않는다."""
    sources = load_sources(data_dir)
    dictionary, dictionary_sha256 = load_dictionary()
    linked = link(sources.sites, dictionary)
    relations = shapely_relations([s.shape for s in sources.sites])
    spatial = _checked_spatial(database_url, sources.sites, linked, relations)
    return GraphDocument(
        schema_version=1,
        created_at=created_at,
        analysis_id=sources.analysis_id,
        inputs=GraphInputs(
            context_sha256=sources.context_sha256,
            attributes_sha256=sources.attributes_sha256,
            descriptions_sha256=sources.descriptions_sha256,
            dictionary_sha256=dictionary_sha256,
            dictionary_version=dictionary.version,
        ),
        spatial=spatial,
        heritage=[_heritage(s) for s in sources.sites],
        entities=linked.entities,
        sentences=linked.sentences,
        mentions=linked.mentions,
        relations=[_relation(r) for r in relations],
        summary=_summary(sources.sites, linked, relations),
        notes=list(NOTES),
    )
