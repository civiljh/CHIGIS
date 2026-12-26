"""자동 위치 맞춤의 설정. ADR-0009와 작업 지시에서 고정한 값이며 결과를 본 뒤 바꾸지 않는다."""

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class GeorefSettings:
    # 방향장
    scale: int = 4
    """방향장을 줄이는 배수(원본 4×4화소가 줄인 화소 하나)."""
    pixel_m: float = 3.2
    """원본 화소 한 칸의 땅 위 길이(m)."""
    gradient_sigma_px: float = 1.6
    """옛 지도의 가우스 미분(원본 화소)."""
    field_sigma: float = 2.0
    """줄인 화소에서 방향장을 고르는 정도."""
    magnitude_percentile: float = 20.0
    """옛 지도의 방향장을 나눌 때 |J|에 더하는 분위수(%)."""
    dem_sigma: float = 1.0
    """표고 자료를 먼저 고르는 정도(표고 화소)."""
    dem_gradient_sigma: float = 1.0
    """읽은 높이의 미분(줄인 화소)."""
    full_slope: float = 0.12
    """이 경사 이상이면 방향을 온전히 쓴다. 그보다 평평하면 비례해서 줄인다."""

    # 창 (줄인 화소)
    window: int = 192
    step: int = 100
    search: int = 24
    frame_margin: int = 4
    """도곽선에서 창의 절반 + search + frame_margin만큼 안쪽만 쓴다."""
    peak_radius: int = 8
    """'나머지'는 가장 높은 자리에서 이 거리(줄인 화소) 밖이다."""

    # 버리는 기준
    min_contrast: float = 5.0
    min_ratio: float = 1.2
    outlier_factor: float = 4.0
    mad_scale: float = 1.48
    mad_floor_px: float = 0.5
    """이상값을 가를 때 중앙절대편차에 더하는 값(원본 화소)."""

    # 교차검증
    block_px: int = 1600
    exclusion_px: int = 800
    min_train: int = 12

    @property
    def reduced_pixel_m(self) -> float:
        return self.scale * self.pixel_m

    @property
    def window_m(self) -> float:
        return self.window * self.reduced_pixel_m

    @property
    def step_m(self) -> float:
        return self.step * self.reduced_pixel_m

    @property
    def search_m(self) -> float:
        return self.search * self.reduced_pixel_m


SETTINGS: Final = GeorefSettings()
