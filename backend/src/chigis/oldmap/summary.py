"""명령이 끝난 뒤 보여 주는 요약."""

from chigis.oldmap.result import OldmapDocument


def summary_lines(document: OldmapDocument) -> list[str]:
    test = document.test
    shown = [s.name for s in document.symbols if s.shown]
    total = sum(c.cells for c in document.classes)
    lines = [
        f"옛 지도가 있는 칸 {total:,}곳: "
        + ", ".join(f"{c.name} {c.cells:,}" for c in document.classes),
        f"AI가 읽은 라벨과 같은 비율(읽은 칸 {test.known.cells}곳): {test.known.share[0]}% "
        f"(90% 범위 {test.known.share[1]}–{test.known.share[2]}%)",
        f"점으로 보이는 기호: {', '.join(shown)}",
    ]
    for tiles in (document.land_tiles, document.symbol_tiles):
        lines.append(
            f"타일 {tiles.layer}: {tiles.count:,}장, {tiles.size_bytes / 1_000_000:.1f} MB"
        )
    return lines
