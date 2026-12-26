"""결과 형식의 규칙: 버린 까닭, 도엽과 시험판의 짝, ID, 모르는 항목과 숫자가 아닌 값."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from chigis.georef.result import GeorefDocument

SAMPLE = Path(__file__).resolve().parents[1] / "api" / "extension_samples" / "georef.json"


def sample() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(SAMPLE.read_text(encoding="utf-8"))
    return document


def check(document: dict[str, Any]) -> GeorefDocument:
    return GeorefDocument.model_validate_json(json.dumps(document, ensure_ascii=False))


def test_the_sample_is_a_valid_document() -> None:
    parsed = check(sample())

    assert parsed.transforms[0].id == "corners"
    assert parsed.points[1].reason == "weak"
    assert json.loads(parsed.model_dump_json()) == sample()


def edit(path: str, value: Any) -> dict[str, Any]:
    document = sample()
    target: Any = document
    keys = [int(key) if key.isdigit() else key for key in path.split(".")]
    for key in keys[:-1]:
        target = target[key]
    target[keys[-1]] = value
    return document


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("points.0.reason", "weak"),
        ("points.1.reason", None),
        ("points.0.sheet", "zz000zz0000"),
        ("points.1.id", "1-01-01"),
        ("sheets", sample()["sheets"] * 2),
        ("transforms.1.id", "corners"),
        ("trial.transform", "corners"),
        ("transforms", sample()["transforms"][:2]),
    ],
)
def test_inconsistent_documents_are_rejected(path: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        check(edit(path, value))


@pytest.mark.parametrize(
    "path", ["points.0.contrast", "tiles.bounds.1", "verification.clear.change.mean_m"]
)
def test_values_that_are_not_numbers_are_rejected(path: str) -> None:
    with pytest.raises(ValidationError):
        check(edit(path, float("nan")))


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        check(edit("unexpected", 1))
