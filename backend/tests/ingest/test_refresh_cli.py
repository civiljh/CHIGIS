"""`chigis check-updates` 명령: 화면 문구, 끝내는 코드, 안내한 다음 할 일이 실제로 되는지."""

import json
import re
import shlex
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path

import pytest
from shapely.geometry import box

from chigis import cli
from chigis.cli import main
from chigis.ingest import runner
from chigis.ingest.registry import REGISTRY
from tests.data_support import (
    DetailSpec,
    ListEntry,
    build_boundary_zip,
    build_empty_region_zip,
    build_world,
    detail_xml,
    fake_code,
    make_rig,
)
from tests.ingest.test_refresh import (
    C1,
    C2,
    C3,
    C4,
    COORDINATE,
    EXTRA,
    START,
    Setup,
    list_bytes,
    new_site,
    reshaped,
    site,
    sites_with,
)


@dataclass
class Cli:
    setup: Setup
    capsys: pytest.CaptureFixture[str]

    def run(self, *argv: str) -> tuple[int, str, str]:
        self.capsys.readouterr()
        code = main(list(argv))
        captured = self.capsys.readouterr()
        return code, captured.out, captured.err

    def check(self, *argv: str) -> tuple[int, str, str]:
        return self.run("check-updates", *argv)


@pytest.fixture
def command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Iterator[Cli]:
    rig = make_rig(tmp_path, build_world(extra_list_entries=EXTRA))
    setup = Setup(rig)
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(rig.data_dir))
    monkeypatch.setattr(cli, "CLIENT_FACTORY", setup.client)
    khs_only = tuple(spec for spec in REGISTRY if spec.dataset_id.startswith("khs_"))
    monkeypatch.setattr(runner, "REGISTRY", khs_only)
    assert main(["fetch"]) == 0
    capsys.readouterr()
    rig.server.seen.clear()
    yield Cli(setup, capsys)
    rig.close()


# --- 끝내는 코드와 화면 -------------------------------------------------------------------------


def test_no_changes_exit_with_0(command: Cli) -> None:
    code, out, err = command.check()

    assert code == 0
    assert err == ""
    assert "바뀐 것이 없습니다" in out
    assert "표고" in out
    assert "OpenStreetMap" in out
    assert "data/snapshots/" in out
    assert "다음에 할 일" not in out
    assert str(command.setup.updates / "latest.json") in out


def test_changes_exit_with_3_and_name_heritage_without_coordinates(command: Cli) -> None:
    server = command.setup.rig.server
    server.boundary_zip = build_boundary_zip(
        sites_with(reshaped(C1, box(1_153_000, 1_760_000, 1_153_100, 1_760_102)), add=[new_site()])
    )
    server.list_pages = list_bytes(times={C2: "2026-01-02 09:30:00"}, drop={C3})

    code, out, _ = command.check()

    assert code == 3
    assert "바뀐 것이 있습니다" in out
    for expected in (C1, C2, C3, C4, "시험용 사적 라", "시험용 유산 2", "목록에 없음"):
        assert expected in out
    assert "10,000.0㎡ → 10,200.0㎡" in out
    assert "200.0㎡" in out
    assert COORDINATE.search(out) is None
    latest = json.loads((command.setup.updates / "latest.json").read_text(encoding="utf-8"))
    del latest["baseline"]
    assert COORDINATE.search(json.dumps(latest, ensure_ascii=False)) is None


def test_a_second_run_shows_the_stored_result_with_the_same_code(command: Cli) -> None:
    command.setup.rig.server.list_pages = list_bytes(times={C2: "2026-01-02 09:30:00"})
    assert command.check()[0] == 3
    command.setup.now.value = START + timedelta(hours=3)

    code, out, _ = command.check()

    assert code == 3
    assert "서버에 요청하지 않고" in out
    assert "3시간" in out
    assert "--again" in out
    assert C2 in out
    assert len(command.setup.rig.server.seen) == 2


def test_a_cached_result_older_than_the_stored_data_gives_no_next_steps(command: Cli) -> None:
    command.setup.rig.server.list_pages = list_bytes(times={C2: "2026-01-02 09:30:00"})
    assert command.check()[0] == 3
    command.setup.fetch(force=True)  # 사람이 새 자료를 반영했다
    command.setup.rig.server.seen.clear()

    code, out, _ = command.check()

    assert code == 3
    assert "주의: 그 확인 뒤에 저장해 둔 국가유산 자료가 바뀌었습니다" in out
    assert "--again" in out
    # 주의 문장에도 "다음에 할 일"이 있어, 할 일의 머리글과 명령이 없는지를 본다.
    assert "다음에 할 일 (" not in out
    assert "uv run chigis" not in out
    assert command.setup.rig.server.seen == []


def test_a_changed_designation_code_alone_shows_both_codes(command: Cli) -> None:
    command.setup.rig.server.boundary_zip = build_boundary_zip(
        sites_with(replace(site(C2), kind="13"))
    )

    out = command.check()[1]

    assert "'시험용 보물 나'(보물, 종목코드 12) → '시험용 보물 나'(보물, 종목코드 13)" in out


def test_again_asks_the_server_again(command: Cli) -> None:
    command.check()

    assert command.check("--again")[0] == 0

    assert len(command.setup.rig.server.seen) == 4


def test_a_refusal_exits_with_2(command: Cli) -> None:
    command.setup.rig.server.refuse_from = 1

    code, out, err = command.check()

    assert code == 2
    assert "국가유산청 서버가 요청을 거부해 멈췄습니다" in err
    assert "HTTP 429" in err
    assert "--again" in err
    assert "이어서 받습니다" not in err
    assert "Traceback" not in err
    assert "바뀐 것" not in out
    assert len(command.setup.rig.server.seen) == 1


def test_data_that_cannot_be_trusted_exits_with_1(command: Cli) -> None:
    command.setup.rig.server.boundary_zip = build_empty_region_zip()

    code, out, err = command.check()

    assert code == 1
    assert "받은 자료를 믿을 수 없어 비교하지 않았습니다" in err
    assert "[fail] not_empty" in err
    assert "Traceback" not in err
    assert "바뀐 것" not in out


def test_without_fetched_data_it_asks_to_fetch_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rig = make_rig(tmp_path, build_world())
    setup = Setup(rig)
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(rig.data_dir))
    monkeypatch.setattr(cli, "CLIENT_FACTORY", setup.client)

    assert main(["check-updates"]) == 1

    assert "먼저 chigis fetch를 실행하세요" in capsys.readouterr().err
    assert rig.server.seen == []
    rig.close()


def test_invalid_settings_are_an_error_not_a_refusal(
    command: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CHIGIS_PORT", "0")

    code, _, err = command.check()

    assert code == 1
    assert "CHIGIS_PORT" in err
    assert command.setup.rig.server.seen == []


def test_help_lists_the_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["check-updates", "--help"])

    assert caught.value.code == 0
    out = " ".join(capsys.readouterr().out.split())
    for text in ("0 바뀐 것 없음", "3 바뀐 것 있음", "2 서버가 거부함", "1 그 밖의 오류"):
        assert text in out
    assert "--again" in out
    assert "20시간" in out


def test_top_level_help_lists_the_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])

    assert "check-updates" in capsys.readouterr().out


# --- 안내한 다음 할 일 --------------------------------------------------------------------------


def suggested_fetch(out: str) -> list[str]:
    """화면에 적힌 `uv run chigis fetch …` 명령의 인자."""
    lines = re.findall(r"uv run chigis (fetch --only [^\n(]+)", out)
    assert len(lines) == 1, out
    return shlex.split(lines[0])


def rename_listed_detail_files(out: str) -> list[str]:
    """화면에 적힌 폴더의 상세 응답 파일 이름을 안내대로 바꾼다."""
    folder = re.search(r"폴더: (.+)", out)
    names = re.findall(r"^\s+- (\d{17}\.xml)$", out, flags=re.MULTILINE)
    if folder is None:
        assert names == []
        return []
    for name in names:
        path = Path(folder.group(1).strip()) / name
        path.rename(path.with_name(name + ".old"))
    return names


def test_every_command_in_the_guidance_is_one_the_cli_accepts(command: Cli) -> None:
    command.setup.rig.server.boundary_zip = build_boundary_zip(
        sites_with(replace(site(C1), size=120.0))
    )

    _, out, _ = command.check()

    printed = re.findall(r"uv run chigis ([a-z-]+(?: -*[a-z_]+)*)", out)
    assert [line.split()[0] for line in printed] == [
        "fetch",
        "build",
        "model-card",
        "compare-models",
    ]
    for line in printed:
        cli.build_parser().parse_args(line.split())


def test_a_mistyped_option_is_not_reported_as_a_refusal(command: Cli) -> None:
    code, _, err = command.check("--nope")

    assert code == 1
    assert "--nope" in err
    assert command.setup.rig.server.seen == []


def follow_the_guidance(command: Cli, out: str) -> list[str]:
    """안내를 그대로 따라 한다. 요청의 (종류, 유산 코드)를 돌려준다."""
    server = command.setup.rig.server
    rename_listed_detail_files(out)
    server.seen.clear()
    code, _, err = command.run(*suggested_fetch(out))
    assert code == 0, err
    return [f"{seen.kind}:{seen.code}" if seen.code else seen.kind for seen in server.seen]


def assert_reflected(command: Cli) -> None:
    code, out, err = command.check("--again")
    assert (code, "바뀐 것이 없습니다" in out) == (0, True), out + err


def test_following_the_guidance_for_changed_heritage_requests_only_what_changed(
    command: Cli,
) -> None:
    server = command.setup.rig.server
    server.boundary_zip = build_boundary_zip(sites_with(add=[new_site()]))
    server.list_pages = list_bytes(
        times={C2: "2026-01-02 09:30:00"}, add=[ListEntry(C4, reg_dt="2026-01-05 09:00:00")]
    )
    server.details[C2] = detail_xml(DetailSpec(C2, name="시험용 고친 이름"))
    server.details[C4] = detail_xml(DetailSpec(C4, name="시험용 사적 라"))

    code, out, _ = command.check()

    assert code == 3
    assert "chigis build" in out
    assert "분석 ID와 점수가 바뀝니다" in out
    assert suggested_fetch(out) == [
        "fetch",
        "--only",
        "khs_designated_boundary",
        "khs_heritage_attributes",
        "--force",
    ]
    requested = follow_the_guidance(command, out)
    assert requested == ["boundary", "list", f"detail:{C2}", f"detail:{C4}"]
    attributes = json.loads(
        (command.setup.data_dir / "raw" / "khs_heritage_attributes" / "attributes.json").read_text(
            encoding="utf-8"
        )
    )
    assert attributes[C2]["name"] == "시험용 고친 이름"
    assert attributes[C2]["source_updated_at"] == "2026-01-02T09:30:00"
    assert_reflected(command)


def test_following_the_guidance_for_a_new_update_time_requests_only_that_detail(
    command: Cli,
) -> None:
    command.setup.rig.server.list_pages = list_bytes(times={C2: "2026-01-02 09:30:00"})

    code, out, _ = command.check()

    assert code == 3
    assert suggested_fetch(out) == ["fetch", "--only", "khs_heritage_attributes", "--force"]
    assert follow_the_guidance(command, out) == ["list", f"detail:{C2}"]
    assert_reflected(command)


def test_following_the_guidance_for_a_reshaped_zone_fetches_only_the_boundary(
    command: Cli,
) -> None:
    command.setup.rig.server.boundary_zip = build_boundary_zip(
        sites_with(replace(site(C1), size=120.0))
    )

    code, out, _ = command.check()

    assert code == 3
    assert suggested_fetch(out) == ["fetch", "--only", "khs_designated_boundary", "--force"]
    assert ".xml" not in out
    assert follow_the_guidance(command, out) == ["boundary"]
    assert_reflected(command)


def test_following_the_guidance_for_a_new_city_item_fetches_only_the_list(
    command: Cli,
) -> None:
    command.setup.rig.server.list_pages = list_bytes(add=[ListEntry(fake_code("31", 11))])

    code, out, _ = command.check()

    assert code == 3
    assert "분석에 쓰지 않습니다" in out
    assert "chigis build는 하지 않아도" in out
    assert "uv run chigis build" not in out
    assert suggested_fetch(out) == ["fetch", "--only", "khs_heritage_attributes", "--force"]
    assert follow_the_guidance(command, out) == ["list"]
    assert_reflected(command)


def test_following_the_guidance_for_removed_heritage_is_reflected(command: Cli) -> None:
    server = command.setup.rig.server
    server.boundary_zip = build_boundary_zip(sites_with(drop={C3}))
    server.list_pages = list_bytes(drop={C3})

    code, out, _ = command.check()

    assert code == 3
    assert follow_the_guidance(command, out) == ["boundary", "list"]
    assert_reflected(command)
