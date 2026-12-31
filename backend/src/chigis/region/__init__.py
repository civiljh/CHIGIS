"""도시 프로필.

도시마다 다른 값(지역 코드, 관계 번호, 범위, 검사 기준, 이름)은 `profiles/<이름>.json`에 있고
`current()`로 읽는다. 둘째 도시는 프로필 파일을 더하고 `CHIGIS_REGION`으로 고른다.
`geo.crs`가 가져다 쓰므로 무거운 라이브러리를 가져오지 않는다.
"""

from chigis.region.active import DEFAULT_REGION, REGION_ENV, current, use
from chigis.region.errors import RegionError
from chigis.region.josa import particle, with_josa
from chigis.region.loader import available_regions, load_profile, load_region
from chigis.region.profile import RegionProfile

__all__ = [
    "DEFAULT_REGION",
    "REGION_ENV",
    "RegionError",
    "RegionProfile",
    "available_regions",
    "current",
    "load_profile",
    "load_region",
    "particle",
    "use",
    "with_josa",
]
