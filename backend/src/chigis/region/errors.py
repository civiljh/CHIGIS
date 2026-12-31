"""도시 프로필의 오류. 메시지는 사용자에게 그대로 보여 줄 수 있는 한국어 문장이다."""

from chigis.geo.errors import GeoError


class RegionError(GeoError):
    """모르는 도시 이름이거나 프로필 파일이 틀림.

    `GeoError`의 하위 클래스라 `chigis build`가 다른 입력 오류처럼 알리고 끝낸다.
    """
