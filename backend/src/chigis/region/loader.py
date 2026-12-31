"""프로필 파일(`profiles/<이름>.json`)을 읽어 확인한다. 틀리면 어느 칸이 왜 틀렸는지 말한다."""

from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Final

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from chigis.region.errors import RegionError
from chigis.region.profile import RegionProfile

PROFILE_DIR: Final = "profiles"
SUFFIX: Final = ".json"

_KOREAN: Final = {
    "missing": "값이 없습니다.",
    "extra_forbidden": "알 수 없는 칸입니다.",
    "string_type": "글자여야 합니다.",
    "string_too_short": "비어 있습니다.",
    "string_pattern_mismatch": "형식이 맞지 않습니다.",
    "int_type": "정수여야 합니다.",
    "float_type": "숫자여야 합니다.",
    "finite_number": "유한한 숫자여야 합니다.",
    "bool_type": "true 또는 false여야 합니다.",
    "tuple_type": "목록이어야 합니다.",
    "too_short": "항목이 모자랍니다.",
    "too_long": "항목이 너무 많습니다.",
    "model_type": "{...} 묶음이어야 합니다.",
    "greater_than": "값이 너무 작습니다.",
    "greater_than_equal": "값이 너무 작습니다.",
    "less_than_equal": "값이 너무 큽니다.",
    "json_invalid": "JSON 형식이 아닙니다.",
}


def _describe(error: ErrorDetails) -> str:
    where = ".".join(str(part) for part in error["loc"]) or "(파일 전체)"
    if error["type"] == "value_error":
        what = str(error["ctx"]["error"])
    else:
        what = _KOREAN.get(error["type"], f"값이 올바르지 않습니다({error['msg']}).")
    return f"  - {where}: {what}"


def load_profile(path: Traversable | Path) -> RegionProfile:
    """파일 하나를 읽는다. 없거나 틀리면 RegionError."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise RegionError(f"도시 프로필 파일을 읽을 수 없습니다: {path}") from exc
    try:
        return RegionProfile.model_validate_json(data)
    except ValidationError as exc:
        lines = [f"도시 프로필 {path.name}이(가) 올바르지 않습니다."]
        lines += [_describe(error) for error in exc.errors()]
        raise RegionError("\n".join(lines)) from exc


def _folder() -> Traversable:
    return resources.files("chigis.region").joinpath(PROFILE_DIR)


def available_regions() -> tuple[str, ...]:
    """함께 담긴 프로필의 이름."""
    return tuple(
        sorted(
            item.name.removesuffix(SUFFIX)
            for item in _folder().iterdir()
            if item.name.endswith(SUFFIX)
        )
    )


def load_region(name: str) -> RegionProfile:
    """이름으로 고른다. 모르는 이름이면 쓸 수 있는 이름을 말한다."""
    names = available_regions()
    if name not in names:
        raise RegionError(f"모르는 도시 이름입니다: {name!r}. 쓸 수 있는 이름: {', '.join(names)}")
    return load_profile(_folder().joinpath(name + SUFFIX))
