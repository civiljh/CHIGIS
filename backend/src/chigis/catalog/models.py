"""데이터 카탈로그 항목. 사람이 관리하는 설명이며 수집할 때마다 달라지는 값은 담지 않는다.

수집 시각, 파일 해시, 건수, 품질 검사 결과는 `data/raw/<dataset_id>/manifest.json`에 있다
(`chigis.catalog.manifest`).
"""

import re
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

LicenseStatus = Literal["confirmed", "unconfirmed"]
DataStatus = Literal["real", "simulated", "experimental", "unknown"]
SensitiveLevel = Literal["public", "restricted"]

DATASET_ID_PATTERN: Final = r"^[a-z][a-z0-9_]{0,63}$"
DATASET_ID_RE: Final = re.compile(DATASET_ID_PATTERN)
CATALOG_SCHEMA_VERSION: Final = 1


class DatasetRecord(BaseModel):
    """데이터셋 하나의 출처·이용 조건·좌표계·상태.

    값이 없으면 키를 생략하지 않고 `null`로 둔다(모든 필드가 필수이며 `None`을 허용한다).
    """

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(
        pattern=DATASET_ID_PATTERN, description="영문 소문자·숫자·밑줄로 된 식별자"
    )
    title: str = Field(min_length=1, description="사람이 읽는 이름")
    source_org: str = Field(min_length=1, description="제공 기관")
    source_url: str | None = Field(pattern=r"^https?://", description="출처 주소. 없으면 null")
    license: str | None = Field(description="이용 조건 설명. 확인하지 못했으면 그 사실을 적는다")
    license_status: LicenseStatus = Field(
        description="confirmed: 이용 조건을 확인함, unconfirmed: 확인하지 못함"
    )
    attribution: list[str] | None = Field(
        description="화면과 보고서에 표시할 출처 표기 문구. 요구 사항을 모르면 null"
    )
    valid_time: str | None = Field(description="데이터 기준 시점. 제공 기관이 밝히지 않았으면 null")
    crs: str | None = Field(description="원본 좌표계(예: EPSG:5179). 표기가 없으면 null")
    geometry_type: str | None = Field(description="기하 유형. 표 형태 자료는 null")
    record_unit: str = Field(min_length=1, description="수량(record_count)의 단위: 건, 화소, 장")
    spatial_resolution: str | None = Field(description="공간 해상도. 알려지지 않았으면 null")
    data_status: DataStatus = Field(description="real, simulated, experimental, unknown")
    sensitive_level: SensitiveLevel = Field(description="public 또는 restricted")
    spatial_extent: str = Field(min_length=1, description="자료가 덮는 범위")
    processing_crs: str | None = Field(
        description="계산하거나 그릴 때의 좌표계. 좌표를 쓰지 않는 자료는 null"
    )
    processing: str = Field(min_length=1, description="받은 뒤 쓰기까지 거친 변환")
    position_error: str | None = Field(
        description="제공 기관이 밝혔거나 직접 잰 위치 오차. 모르면 null"
    )
    in_analysis: bool = Field(description="위험도·신뢰도·불확실성 계산에 쓰면 true")
    purpose: str = Field(min_length=1, description="어디에 쓰는지")
    exclusion_reason: str | None = Field(
        description="계산에 쓰지 않은 까닭. in_analysis가 true이면 null"
    )
    notes: str | None = Field(description="한계와 주의 사항")

    @model_validator(mode="after")
    def _reason_matches_use(self) -> Self:
        if self.in_analysis:
            if self.exclusion_reason is not None:
                raise ValueError(
                    "계산에 쓰는 자료(in_analysis가 true)의 exclusion_reason은 null이어야 합니다."
                )
        elif self.exclusion_reason is None or not self.exclusion_reason.strip():
            raise ValueError(
                "계산에 쓰지 않는 자료(in_analysis가 false)는 "
                "exclusion_reason에 까닭을 적어야 합니다."
            )
        return self


class CatalogFile(BaseModel):
    """`data/catalog/datasets.json`의 최상위 형식."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    datasets: list[DatasetRecord]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        seen: set[str] = set()
        for record in self.datasets:
            if record.dataset_id in seen:
                raise ValueError(f"dataset_id가 중복되었습니다: {record.dataset_id}")
            seen.add(record.dataset_id)
        return self
