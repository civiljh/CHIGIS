"""종목 이름 → 유산 종류 분류가 ADR-0006의 표와 같은지 확인한다."""

import pytest

from chigis.zone.designation import classify_designation
from tests.zone.support import REPO_ROOT

_ADR = REPO_ROOT / "docs" / "DECISIONS" / "0006-zone-analysis.md"
_KIND_BY_ROW_LABEL = {"문화유산": "cultural", "자연유산": "natural", "등록문화유산": "registered"}


def _adr_table() -> dict[str, str]:
    """ADR의 종류 표를 읽어 종목 이름 → 종류로 만든다."""
    table: dict[str, str] = {}
    for line in _ADR.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] in _KIND_BY_ROW_LABEL and "," in cells[1]:
            for designation in cells[1].split(","):
                table[designation.strip()] = _KIND_BY_ROW_LABEL[cells[0]]
    return table


def test_the_adr_table_was_found_with_all_fourteen_designations() -> None:
    assert len(_adr_table()) == 14


def test_every_designation_in_the_adr_table_has_the_same_kind() -> None:
    for designation, kind in _adr_table().items():
        assert classify_designation(designation) == kind, designation


@pytest.mark.parametrize(
    ("designation", "kind"),
    [
        ("국보", "cultural"),
        ("사적", "cultural"),
        ("시도기념물", "cultural"),
        ("문화유산자료", "cultural"),
        ("천연기념물", "natural"),
        ("명승", "natural"),
        ("시도자연유산", "natural"),
        ("국가등록문화유산", "registered"),
        ("시도등록문화유산", "registered"),
        (" 사적 ", "cultural"),
    ],
)
def test_known_designations(designation: str, kind: str) -> None:
    assert classify_designation(designation) == kind


@pytest.mark.parametrize(
    "designation", ["", "보호수", "시도 유형문화유산", "사적지", "SITE", "국가 보물"]
)
def test_unknown_designations_are_not_guessed(designation: str) -> None:
    assert classify_designation(designation) is None
