import re

from chigis.geo.features import (
    AVAILABLE_FEATURES,
    FEATURE_DEFINITIONS,
    FEATURE_SET_VERSION,
    MISSING_FEATURES,
    FeatureStatus,
)
from chigis.geo.tables import FEATURES_SCHEMA

HANGUL = re.compile("[가-힣]")


def test_ten_available_features_in_the_documented_order() -> None:
    assert AVAILABLE_FEATURES == (
        "elevation_m",
        "slope_deg",
        "relief_500m",
        "tpi_500m",
        "dist_water_m",
        "dist_river_m",
        "tree_fraction",
        "crop_fraction",
        "built_fraction",
        "water_fraction",
    )


def test_missing_features_are_listed_but_have_no_column() -> None:
    assert MISSING_FEATURES == (
        "geology",
        "soil",
        "historical_waterways",
        "historic_roads",
        "historical_maps",
        "survey_history",
    )
    columns = set(FEATURES_SCHEMA.names)
    assert columns.isdisjoint(MISSING_FEATURES)


def test_table_columns_follow_the_documented_order() -> None:
    assert FEATURES_SCHEMA.names == [
        "cell_id",
        "easting",
        "northing",
        "lon",
        "lat",
        *AVAILABLE_FEATURES,
    ]


def test_every_available_feature_is_float32() -> None:
    for name in AVAILABLE_FEATURES:
        assert str(FEATURES_SCHEMA.field(name).type) == "float", name


def test_definitions_have_unique_names_and_korean_descriptions() -> None:
    names = [definition.name for definition in FEATURE_DEFINITIONS]

    assert len(names) == len(set(names)) == 16
    for definition in FEATURE_DEFINITIONS:
        assert HANGUL.search(definition.description), definition.name


def test_available_features_name_their_source_and_unit() -> None:
    for definition in FEATURE_DEFINITIONS:
        if definition.status is FeatureStatus.AVAILABLE:
            assert definition.unit, definition.name
            assert definition.source_dataset, definition.name
        else:
            assert definition.unit is None
            assert definition.source_dataset is None
            assert definition.source_resolution_m is None


def test_sources_and_resolutions_match_the_data_catalog() -> None:
    by_name = {definition.name: definition for definition in FEATURE_DEFINITIONS}

    assert by_name["elevation_m"].source_dataset == "cop_dem_glo30"
    assert by_name["elevation_m"].source_resolution_m == 30.0
    assert by_name["dist_river_m"].source_dataset == "osm_gyeongju"
    assert by_name["dist_river_m"].source_resolution_m is None
    assert by_name["tree_fraction"].source_dataset == "esa_worldcover_2021"
    assert by_name["tree_fraction"].source_resolution_m == 10.0


def test_definition_is_json_ready() -> None:
    as_dict = FEATURE_DEFINITIONS[0].as_dict()

    assert set(as_dict) == {
        "name",
        "status",
        "unit",
        "source_dataset",
        "source_resolution_m",
        "description",
    }
    assert as_dict["status"] == "available"


def test_feature_set_version_is_pinned() -> None:
    assert FEATURE_SET_VERSION == "features-1.0"
