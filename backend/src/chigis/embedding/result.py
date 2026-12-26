"""`data/embedding/embedding.json`의 형식. `python -m chigis.embedding`이 만들고 서버는 읽기만 한다.

비율과 차이의 모양은 `validation.json`·`model_comparison.json`과 같고 값은 0.1 단위(%, %p)다. 값은
조사 우선순위를 견주는 순위에서 나온 것이며 유산의 발견 확률이 아니다. 서버가 이 모듈을 가져오므로
pydantic 말고는 가져오지 않는다.
"""

from datetime import date
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

DIRNAME: Final = "embedding"
DOCUMENT_NAME: Final = "embedding.json"

ModelKey = Literal["current", "ring", "own"]


class _Result(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Source(_Result):
    dataset_id: str
    title: str
    year: int
    license: str
    attribution: list[str]
    source_url: str
    resolution_m: int
    dimensions: int
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class FeatureSummary(_Result):
    cells: int
    ring_inner_m: int
    ring_outer_m: int
    zone_share_limit_percent: int
    zone_not_excluded_cells: int = Field(description="구역을 빼지 않고 둘레를 평균한 격자 수")
    ring_valid_pixels_min: int
    ring_valid_pixels_median: float
    zone_pixel_percent: float = Field(description="유효한 둘레 화소 가운데 구역 화소의 비율")


class Model(_Result):
    key: ModelKey
    name: str
    description: str
    judged: bool = Field(description="채택 기준을 적용하는 모델인지")
    settings: dict[str, JsonValue]


class Captured(_Result):
    area_percent: int
    site_percent: float
    low: float
    high: float


class Difference(_Result):
    area_percent: int
    difference: float
    low: float
    high: float


class CapturedByModel(_Result):
    current: list[Captured]
    ring: list[Captured]
    own: list[Captured]


class DifferencesByModel(_Result):
    ring: list[Difference]
    own: list[Difference]


class Differences(_Result):
    full: DifferencesByModel
    environment_only: DifferencesByModel


class ByBuffer(_Result):
    buffer_m: int
    full: CapturedByModel
    environment_only: CapturedByModel
    differences: Differences


class AdoptionResult(_Result):
    key: Literal["ring"]
    met: bool
    reasons: list[str]


class NotApplied(_Result):
    key: Literal["own"]
    reason: str


class Adoption(_Result):
    rule: str
    models: list[AdoptionResult]
    not_applied: list[NotApplied]


class EmbeddingDocument(_Result):
    schema_version: Literal[1]
    created_at: date
    analysis_id: str = Field(min_length=1)
    model_version: str
    site_count: int
    block_count: int
    block_size_m: int
    interval_percent: int
    bootstrap_runs: int
    seed: int
    package_versions: dict[str, str]
    source: Source
    features: FeatureSummary
    models: list[Model]
    by_buffer: list[ByBuffer]
    adoption: Adoption
    findings: list[str]
    caveats: list[str]
