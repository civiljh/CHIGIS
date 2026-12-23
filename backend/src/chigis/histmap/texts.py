"""과거 지도의 데이터셋 ID와 화면·보고서에 그대로 보여 주는 문구."""

from typing import Final

DATASET_ID: Final = "stanford_topo50k_1936"
TITLE: Final = "1:50,000 지형도 (1914–1915년 측도, 1936–1937년 수정)"
LICENSE: Final = "Public Domain Mark 1.0"
ATTRIBUTION: Final = ("스탠퍼드대학교 도서관 (원자료: 조선총독부·육지측량부)",)
NOTES: Final = (
    "위치 차이는 산봉우리 11곳에서 잰 값입니다. 옛 지도의 위치는 수십 m 어긋날 수 있습니다.",
    "땅 이름과 유산 이름은 당시의 것이라 지금과 다를 수 있습니다.",
    "일제강점기에 군사 목적으로 만든 지도입니다.",
    "위험도 계산에는 쓰지 않았습니다.",
    "시의 북쪽, 남쪽, 서쪽 끝에는 이 지도가 없습니다.",
)


def source_url(sheet_id: str) -> str:
    """도엽의 설명 주소(스탠퍼드대학교 도서관 PURL)."""
    return f"https://purl.stanford.edu/{sheet_id}"
