"""명령이 끝에 적는 한국어 요약."""

from collections import Counter

from chigis.georef.result import GeorefCompared, GeorefDocument, GeorefStats


def _sheet_lines(document: GeorefDocument) -> list[str]:
    lines = ["도엽별 창과 쓸 수 있는 기준점"]
    for sheet in document.sheets:
        dropped = Counter(p.reason for p in document.points if p.sheet == sheet.id and not p.used)
        lines.append(
            f"  {sheet.name_ko}: 창 {sheet.windows}개 중 {sheet.used}곳 사용 "
            f"(버림: weak {dropped['weak']}, ambiguous {dropped['ambiguous']}, "
            f"outlier {dropped['outlier']})"
        )
    return lines


def _numbers(stats: GeorefStats | None) -> str:
    if stats is None:
        return "   -      -       -       -  "
    return f"{stats.points:5d} {stats.median_m:6.1f} {stats.p90_m:7.1f} {stats.rmse_m:7.1f}"


def _table_lines(document: GeorefDocument) -> list[str]:
    names = "·".join(sheet.name_ko for sheet in document.sheets)
    lines = [
        "변환 비교 (교차검증, 자동 기준점과의 어긋남 m)",
        f"    점  중앙값     90%    RMSE | 도엽별 중앙값({names}) | 변환",
    ]
    for transform in document.transforms:
        medians = " ".join(
            "   -  " if stats is None else f"{stats.median_m:6.1f}"
            for stats in (transform.sheets.get(sheet.id) for sheet in document.sheets)
        )
        lines.append(f"  {_numbers(transform.overall)} | {medians} | {transform.name}")
    return lines


def _verdict_line(label: str, compared: GeorefCompared) -> list[str]:
    now, trial, change = compared.now, compared.trial, compared.change
    return [
        f"  {label} {compared.points}곳 (블록 {compared.blocks}개)",
        f"    지금 방식  중앙값 {now.median_m:.1f}  90% {now.p90_m:.1f}  평균 {now.mean_m:.1f}",
        f"    시험판     중앙값 {trial.median_m:.1f}  90% {trial.p90_m:.1f}  "
        f"평균 {trial.mean_m:.1f}",
        f"    (시험판 − 지금) 평균 {change.mean_m:.1f}, 90% 범위 {change.low_m:.1f} ~ "
        f"{change.high_m:.1f}",
    ]


def summary_lines(document: GeorefDocument) -> list[str]:
    """도엽별 창과 기준점, 변환 비교표, 시험판, 확인 지점 판정, 타일."""
    verification = document.verification
    tiles = document.tiles
    lines = ["", *_sheet_lines(document), "", *_table_lines(document), ""]
    lines.append(f"시험판: {document.trial.name} (교차검증 중앙값이 가장 작은 변환)")
    lines.append("확인 지점의 오차 (m, 표고 자료의 봉우리까지의 거리)")
    lines.extend(_verdict_line("분명한 봉우리", verification.clear))
    lines.extend(_verdict_line("전체", verification.all))
    lines.append(f"판정: {verification.statement}")
    if verification.note is not None:
        lines.append(verification.note)
    lines.append(f"타일 {tiles.count:,}개, {tiles.size_bytes / 1024 / 1024:.1f}MB")
    return lines
