"""자리를 만드는 방법의 상수. ADR-0013과 작업 지시에서 고정한 값이다.

`hidden test`(아는 주소를 숨기고 다시 찾기)의 결과를 보고 바꾸면 그 시험이 확인이 아니게 되므로,
바꾸면 다시 재서 ADR에 적는다.
"""

from typing import Final

# 숨기는 시험: 아는 주소마다 세 번, 고정한 씨앗으로 뽑는다.
SEED: Final = 20261224
DRAWS: Final = 3
# 오차표의 칸은 서로 다른 아는 주소 30곳부터 쓴다.
MIN_KNOWN: Final = 30

GAP_M: Final = 300.0
"""도로 조각을 곧은 선으로 이은 것이 이보다 길면 모양을 모르는 곳으로 본다."""
SNAP_M: Final = 150.0
"""아는 자리가 도로에서 이보다 가까울 때만 번호와 거리를 잇는다."""
NEAR_SUB: Final = 3
"""부번이 이 값 이하인 아는 자리는 도로 가까이에 있다고 본다."""
NUMBER_M: Final = 10.0
"""건물번호 1이 도로를 따라 나아가는 거리(도로명주소 부여 규칙). 부번도 갈라진 길을 따라 같다."""

TOWN_FAR_M: Final = 2000.0
TOWN_MIN: Final = 5
"""같은 동·리의 아는 건물(다섯 곳부터)에서 `TOWN_FAR_M`보다 먼 후보는 버린다."""

# 오차표 칸을 나누는 경계
REACH_M: Final = (20, 60, 120, 250, 500, 1000)
SUB_EDGES: Final = (4, 11)
LOT_EDGES: Final = (1, 3, 10, 30)
SPREAD_M: Final = (60, 200)

# 밝히는 거리 = 90% 값 + MARGIN_M을 띠로 올린 값. 500m를 넘으면 자리를 주지 않는다.
# 상가는 길가에 있어 도로에서 물러난 집보다 오차가 작게 나오므로 더한다.
MARGIN_M: Final = 60.0
BANDS_M: Final = (150, 300, 500)

BUILDING_WITHIN_M: Final = 100
"""가게 좌표로 찍은 자리의 원 반지름."""
ENTRANCE_BOX_M: Final = 100
"""출입구 좌표의 지도 범위. 거리는 밝히지 않는다."""
AREA_MARGIN_M: Final = 100.0
"""동·리의 네모에 사방으로 더하는 여백."""
AREA_MIN_POINTS: Final = 5
"""동·리의 아는 자리가 이보다 적으면 읍·면·동 전체의 네모를 쓴다."""

# 번호로 도로를 따라갈 때
OUTLIER_M: Final = 200.0
OUTLIER_FACTOR: Final = 4.0
"""번호에서 셈한 자리와의 차이가 이 값(또는 중앙값의 4배)을 넘는 아는 자리는 쓰지 않는다."""
DIRECTION_SPAN: Final = 6
"""아는 번호가 이만큼 벌어져 있어야 흩어진 정도로 방향을 고른다."""
SHAPE_OVER_M: Final = 30.0
SPREAD_LIMIT_M: Final = 20.0
"""도로 밖이나 틈으로 30m 넘게 벗어났거나 번호의 흩어짐이 20m를 넘으면 오차표의 다른 칸을 쓴다."""

# 지번 이웃
LOT_NEIGHBOURS: Final = 3
LOT_SUB_WEIGHT: Final = 0.01
LOT_SUB_CAP: Final = 0.5
"""본번이 먼저이고 부번은 같은 본번 안에서만 차례를 가른다."""

# 1단계에서 믿을 만한 자리로 보는 어림
TRUSTED_SAME_M: Final = 60.0
TRUSTED_SHAPE_M: Final = 500.0
TRUSTED_SUB: Final = 5

# 아는 번호가 없는 도로의 방향을 정하는 근거
START_NEAR_M: Final = 60.0
EVIDENCE_LOT_GAP: Final = 10
EVIDENCE_SCATTER_M: Final = 200.0
EVIDENCE_MIN: Final = 3
AGREE_STRONG: Final = 0.9
AGREE_FAIR: Final = 0.75
