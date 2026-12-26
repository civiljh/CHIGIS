"""화면과 결과 파일에 그대로 보여 주는 문구. 판정 문장은 틀에 숫자만 넣는다."""

from typing import Final

from chigis.histmap.texts import ATTRIBUTION, LICENSE

__all__ = ["ATTRIBUTION", "LICENSE", "NOTES", "TILES_TITLE", "TITLE"]

TITLE: Final = "옛 지도 자동 위치 맞춤 (시험판)"
TILES_TITLE: Final = "자동 맞춤 시험판"

NOTES: Final = (
    "자동 기준점은 등고선의 모양을 표고 자료와 맞춰 찾은 자리이며, 평지에는 거의 없습니다.",
    "표의 숫자는 자동 기준점과의 어긋남이며, 따로 고른 봉우리에서 잰 오차와 다릅니다.",
    "봉우리 확인 지점의 기호와 높이는 AI가 그림을 보고 읽었고, 다른 봉우리와 잘못 이어진 곳이 "
    "있을 수 있습니다.",
    "시험판은 도엽마다 따로 맞췄으므로, 도엽이 만나는 곳에서 길이나 등고선이 어긋나 보일 수 "
    "있습니다.",
    "시험판은 위험도 계산에도, 지도 화면의 과거 지도에도 쓰지 않습니다.",
)

_NUMBERS: Final = (
    "따로 고른 확인 지점 {points}곳에서 (시험판 오차 − 지금 방식 오차)의 평균은 {mean}m이고 "
    "90% 범위는 {low}m에서 {high}m입니다."
)
STATEMENT_BETTER: Final = (
    f"{_NUMBERS} 범위가 모두 0보다 작아, 시험판이 지금보다 정확하다고 말할 수 있습니다."
)
STATEMENT_NOT_BETTER: Final = (
    f"{_NUMBERS} 범위가 모두 0보다 작지는 않아, 시험판이 지금보다 나아졌다고 말할 수 없습니다."
)
STATEMENT_P90_NOT_REDUCED: Final = (
    " 다만 오차의 90% 값은 {now}m에서 {trial}m로 줄지 않아, 지금 크게 어긋난 곳까지 "
    "나아졌다는 뜻은 아닙니다."
)
NOTE_ALL_BETTER: Final = (
    "확인 지점 {points}곳 전체로 보면 판정이 다릅니다. 전체의 90% 범위({low}m에서 {high}m)는 모두 "
    "0보다 작아, 지금보다 정확하다고 말할 수 있습니다."
)
NOTE_ALL_NOT_BETTER: Final = (
    "확인 지점 {points}곳 전체로 보면 판정이 다릅니다. 전체의 90% 범위({low}m에서 {high}m)는 모두 "
    "0보다 작지는 않아, 지금보다 나아졌다고 말할 수 없습니다."
)
