"""구역 오류의 코드·상태·메시지가 API.md 6장의 표와 같고, 좌표를 되풀이하지 않는지 확인한다."""

import re

import pytest

from chigis.errors import AppError
from chigis.zone import errors
from tests.zone.support import api_section, assert_no_assertions


def _documented_codes() -> set[str]:
    section = api_section(6)
    return set(re.findall(r"`(zone_[a-z_]+)`", section.split("### 응답")[0]))


def test_the_five_error_codes_are_the_ones_in_the_api_doc() -> None:
    produced = {
        errors.invalid_geometry("이유").code,
        errors.too_small().code,
        errors.too_large().code,
        errors.outside_study_area().code,
        errors.not_analyzable().code,
    }

    assert produced == _documented_codes()
    assert len(produced) == 5


@pytest.mark.parametrize(
    "error",
    [
        errors.invalid_geometry("이유"),
        errors.too_small(),
        errors.too_large(),
        errors.outside_study_area(),
        errors.not_analyzable(),
    ],
)
def test_every_error_is_a_422_with_a_korean_message_and_no_assertions(error: AppError) -> None:
    assert error.status_code == 422
    assert re.search(r"[가-힣]", error.message)
    assert_no_assertions(error.message)


def test_only_the_invalid_geometry_error_carries_a_reason() -> None:
    error = errors.invalid_geometry("선이 서로 교차합니다.")

    assert error.details == {"reason": "선이 서로 교차합니다."}
    assert errors.too_small().details is None
    assert errors.too_large().details is None
    assert errors.outside_study_area().details is None
    assert errors.not_analyzable().details is None


def test_the_not_analyzable_message_does_not_claim_that_it_is_all_water() -> None:
    # 수면과 분석 범위 밖에만 걸친 구역에도 이 오류가 나온다
    message = errors.not_analyzable().message

    assert message == "구역에 분석할 육지가 없습니다. 육지가 들어가도록 다시 그려 주세요."


def test_area_limit_messages_state_the_limits_of_the_api_doc() -> None:
    assert "100㎡" in errors.too_small().message
    assert "100㎢" in errors.too_large().message
