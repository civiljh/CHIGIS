"""도시 이름이 산출물의 문장에 들어가며 분석 ID에는 들어가지 않는다. 자료는 모두 지어낸 것이다.

좌표는 경주시의 인공 자료를 그대로 쓰고 프로필에서 이름만 시험군으로 바꾼다.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from chigis import region
from chigis.geo import build
from chigis.risk.analysis import RiskOptions, compute_risk
from chigis.risk.document import parameters
from chigis.risk.inputs import SOURCE_IDS, load_inputs
from chigis.risk.model_card import load_card_sources, render_model_card
from tests.geo import synthetic as geo_syn
from tests.region.support import SIHEOM
from tests.risk import synthetic as risk_syn
from tests.risk.test_model_card import COUNTS, build_outputs, write_catalog


def renamed() -> region.RegionProfile:
    return region.load_region("gyeongju").model_copy(update={"names": SIHEOM.names})


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("renamed")
    geo_syn.make_raw_dir(folder / "raw")
    zones, attributes = risk_syn.layout(COUNTS, width=20, height=10)
    risk_syn.write_boundary(folder / "raw" / "khs_designated_boundary" / "boundary.gpkg", zones)
    risk_syn.write_attributes(
        folder / "raw" / "khs_heritage_attributes" / "attributes.json", attributes
    )
    with region.use(renamed()):
        build_outputs(folder)
    write_catalog(folder, SOURCE_IDS)
    return folder


def document(data_dir: Path, name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((data_dir / "build" / name).read_text(encoding="utf-8"))
    return loaded


def test_the_built_documents_use_the_citys_name(data_dir: Path) -> None:
    features = document(data_dir, "features.json")
    model = document(data_dir, "risk_model.json")

    assert features["grid"]["inclusion_rule"].startswith("격자 중심이 시험군 경계 안에 있고, ")
    assert model["study_area"]["name"] == "시험군"
    assert model["limitations"][0] == (
        "위험도는 시험군 안에서의 상대 순위이며 유적 발견 확률이나 정확도가 아니다."
    )
    descriptions = {metric["key"]: metric["description"] for metric in model["metrics"]}
    assert descriptions["risk"].startswith("시험군 안에서 ")
    assert "경주" not in json.dumps([features, model], ensure_ascii=False)


def test_the_model_card_uses_the_citys_name(data_dir: Path) -> None:
    with region.use(renamed()):
        card = render_model_card(load_card_sources(data_dir))

    assert "\n시험군 육지 " in card
    assert "- 시험군 밖이나 다른 시대·유형의 유적에 그대로 적용하는 것" in card
    assert "경주" not in card


def test_the_analysis_id_does_not_depend_on_the_profile_names(data_dir: Path) -> None:
    inputs = load_inputs(data_dir / "raw", data_dir / "build")
    options = RiskOptions(uncertainty_runs=5, jobs=1)

    again = compute_risk(inputs, parameters(options), options)  # 이번에는 경주시의 이름으로

    assert again.analysis_id == document(data_dir, "risk_model.json")["analysis_id"]


def test_the_build_command_describes_itself_with_the_city(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with region.use(SIHEOM), pytest.raises(SystemExit):
        build.main(["--help"])

    assert "시험군 100m 격자와 공간 피처를 산출한다." in capsys.readouterr().out
