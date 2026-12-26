"""결과 파일 저장소 `ResultStore`. 문서 모델과 값은 모두 시험용이다."""

import os
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict

from chigis.results import ResultStore, ResultUnavailableError

LOGGER = "chigis.results"
SECOND_NS = 1_000_000_000


class Sample(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value: str


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "sample" / "sample.json"


@pytest.fixture
def store(path: Path) -> ResultStore[Sample]:
    return ResultStore(path, Sample, "시험")


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def set_mtime(path: Path, mtime_ns: int) -> None:
    os.utime(path, ns=(mtime_ns, mtime_ns))


def logged(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == LOGGER]


def fail(store: ResultStore[Sample]) -> ResultUnavailableError:
    with pytest.raises(ResultUnavailableError) as raised:
        store.current()
    return raised.value


def test_no_file_means_not_made(
    store: ResultStore[Sample], path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    without_folder = store.current()
    path.parent.mkdir()

    assert (without_folder, store.current()) == (None, None)
    assert logged(caplog) == []


def test_a_valid_file_is_read(store: ResultStore[Sample], path: Path) -> None:
    write(path, '{"value": "first"}')

    assert store.current() == Sample(value="first")


@pytest.mark.parametrize(
    "content",
    ["{", "", "[]", "{}", '{"value": 1}', '{"value": "a", "unexpected": 1}'],
    ids=["broken-json", "empty", "not-an-object", "missing", "wrong-type", "unknown-field"],
)
def test_a_file_in_another_form_is_unavailable(
    store: ResultStore[Sample], path: Path, content: str, caplog: pytest.LogCaptureFixture
) -> None:
    write(path, content)

    error = fail(store)

    assert "sample.json의 형식이 올바르지 않습니다" in str(error)
    [message] = logged(caplog)
    assert str(error) in message
    assert str(path.parent) not in message


def test_an_unchanged_file_is_not_read_again(store: ResultStore[Sample], path: Path) -> None:
    write(path, '{"value": "aaaa"}')
    first = store.current()
    made = path.stat().st_mtime_ns

    write(path, '{"value": "bbbb"}')
    set_mtime(path, made)

    assert store.current() is first


def test_a_new_time_or_size_is_read_again(store: ResultStore[Sample], path: Path) -> None:
    write(path, '{"value": "aaaa"}')
    assert store.current() == Sample(value="aaaa")
    later = path.stat().st_mtime_ns + SECOND_NS

    write(path, '{"value": "bbbb"}')
    set_mtime(path, later)
    same_size = store.current()
    write(path, '{"value": "ccccc"}')
    set_mtime(path, later)

    assert same_size == Sample(value="bbbb")
    assert store.current() == Sample(value="ccccc")


def test_a_file_replaced_while_it_is_being_read_is_read_again(
    store: ResultStore[Sample], path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(path, '{"value": "old"}')
    read_bytes = Path.read_bytes

    def read_then_replace(self: Path) -> bytes:
        content = read_bytes(self)
        write(self, '{"value": "replaced"}')
        return content

    with monkeypatch.context() as patched:
        patched.setattr(Path, "read_bytes", read_then_replace)
        first = store.current()

    assert first == Sample(value="old")
    assert store.current() == Sample(value="replaced")


def test_a_fixed_file_recovers_and_a_removed_file_is_not_made(
    store: ResultStore[Sample], path: Path
) -> None:
    write(path, "{")
    fail(store)

    write(path, '{"value": "fixed"}')
    fixed = store.current()
    path.unlink()

    assert fixed == Sample(value="fixed")
    assert store.current() is None


def test_the_same_problem_is_logged_once(
    store: ResultStore[Sample], path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write(path, "{")
    for _ in range(3):
        fail(store)
    assert len(logged(caplog)) == 1

    write(path, "[1, 2]")
    fail(store)
    assert len(logged(caplog)) == 2

    # 고친 뒤에 다시 깨지면 다시 알린다.
    write(path, '{"value": "fixed"}')
    store.current()
    write(path, "{")
    fail(store)
    assert len(logged(caplog)) == 3


def test_a_folder_in_place_of_the_file_is_unavailable_without_naming_the_path(
    store: ResultStore[Sample], path: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path.mkdir(parents=True)

    errors = [fail(store), fail(store)]

    assert "sample.json을 읽지 못했습니다" in str(errors[0])
    # 연결된 원인까지 적어도 서버 경로가 나오지 않아야 한다.
    for error in errors:
        assert str(tmp_path) not in "".join(traceback.format_exception(error))
    assert len(logged(caplog)) == 1
    assert str(tmp_path) not in caplog.text


def test_a_file_in_place_of_the_folder_is_an_error_not_a_missing_result(
    store: ResultStore[Sample], path: Path
) -> None:
    path.parent.write_text("", encoding="utf-8")

    assert "읽지 못했습니다" in str(fail(store))


def test_a_read_failure_is_tried_again_although_the_file_did_not_change(
    store: ResultStore[Sample],
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    write(path, '{"value": "a"}')

    def refuse(self: Path) -> bytes:
        raise PermissionError(13, "Permission denied", str(self))

    with monkeypatch.context() as patched:
        patched.setattr(Path, "read_bytes", refuse)
        errors = [fail(store), fail(store)]

    assert store.current() == Sample(value="a")
    assert "Permission denied" in str(errors[0])
    [message] = logged(caplog)
    assert str(path.parent) not in message


def test_requests_that_arrive_together_read_the_file_once(
    store: ResultStore[Sample], path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(path, '{"value": "a"}')
    read_bytes = Path.read_bytes
    reads: list[Path] = []

    def slow(self: Path) -> bytes:
        reads.append(self)
        time.sleep(0.05)
        return read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", slow)
    with ThreadPoolExecutor(max_workers=8) as pool:
        found = list(pool.map(lambda _: store.current(), range(8)))

    assert reads == [path]
    assert all(document is found[0] for document in found)
