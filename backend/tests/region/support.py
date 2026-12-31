"""지어낸 도시 "시험군"의 프로필.

바다 위의 좌표와 있을 수 없는 코드를 써서 실제 도시처럼 보이지 않게 했다.
"""

import json
from pathlib import Path
from typing import Any, Final

from chigis import region

PROFILE_FILE: Final = Path(__file__).with_name("siheom.json")
SIHEOM: Final = region.load_profile(PROFILE_FILE)


def siheom_data() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    return data


def variant(**sections: dict[str, Any]) -> region.RegionProfile:
    """묶음의 일부 값을 바꾼 시험군. 예: `variant(khs={"museum_name": "시험보관소"})`."""
    data = siheom_data()
    for name, changes in sections.items():
        data[name].update(changes)
    return region.RegionProfile.model_validate_json(json.dumps(data, ensure_ascii=False))
