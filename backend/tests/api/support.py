"""API 시험 도우미. 응답의 모양을 docs/API.md의 예시와 비교한다(값은 모두 시험용 인공 값)."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from chigis.config import Settings
from tests.support import make_app


def client_for(data_dir: Path) -> TestClient:
    settings = Settings(_env_file=None, data_dir=data_dir, frontend_dir=data_dir / "no-frontend")
    return TestClient(make_app(settings), raise_server_exceptions=False)


def _reject_constant(value: str) -> Any:
    raise AssertionError(f"JSON이 아닌 값이 응답에 있습니다: {value}")


def strict_json(text: str) -> Any:
    """NaN, Infinity가 있으면 실패한다."""
    return json.loads(text, parse_constant=_reject_constant)


def _kind(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int | float):
        return "number"
    return type(value).__name__


def assert_same_shape(expected: Any, actual: Any, path: str = "$") -> None:
    """키 이름과 순서, 값의 종류가 문서의 예시와 같은지 확인한다.

    목록은 모든 항목을 예시의 첫 항목과 비교한다. 예시가 null인 자리는 어떤 값이든 되고, 예시에
    값이 있는데 실제가 null인 것은 안 된다(null이 될 수 있는 자리는 호출하는 쪽에서 예시를 고친다).
    """
    if expected is None:
        return
    assert actual is not None, f"{path}: null입니다"
    if isinstance(expected, dict):
        assert isinstance(actual, dict), f"{path}: 객체가 아닙니다"
        assert list(actual) == list(expected), f"{path}: {list(actual)} != {list(expected)}"
        for key, value in expected.items():
            assert_same_shape(value, actual[key], f"{path}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list), f"{path}: 목록이 아닙니다"
        if expected:
            assert actual, f"{path}: 비어 있습니다"
            for number, item in enumerate(actual):
                assert_same_shape(expected[0], item, f"{path}[{number}]")
    else:
        assert _kind(actual) == _kind(expected), f"{path}: {actual!r} / 예시 {expected!r}"
