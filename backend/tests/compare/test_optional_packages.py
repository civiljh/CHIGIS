"""`scikit-learn`과 `xgboost`가 없어도 서버와 다른 명령이 동작한다.

두 패키지를 가져오지 못하게 막은 별도 파이썬에서 모든 모듈을 가져오고 앱을 만든다.
"""

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = """
import importlib
import pkgutil
import sys


class Blocked:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("sklearn", "xgboost"):
            raise ImportError("막은 패키지: " + name)
        return None


sys.meta_path.insert(0, Blocked())

import chigis
from chigis.api.app import create_app
from chigis.cli import main

for module in pkgutil.walk_packages(chigis.__path__, "chigis."):
    if not module.name.endswith("__main__"):
        importlib.import_module(module.name)
create_app()
try:
    main(["--help"])
except SystemExit as stopped:
    assert stopped.code == 0
loaded = [name for name in sys.modules if name.split(".")[0] in ("sklearn", "xgboost")]
assert loaded == [], loaded
sys.exit(main(["compare-models"]))
"""


def test_the_server_and_other_commands_work_without_the_model_packages(tmp_path: Path) -> None:
    # 실제 data 폴더를 건드리지 않도록 빈 폴더를 가리킨다.
    environment = {
        **os.environ,
        "CHIGIS_DATA_DIR": str(tmp_path / "data"),
        "PYTHONIOENCODING": "utf-8",
    }

    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", SCRIPT],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        cwd=tmp_path,
        timeout=300,
        check=False,
    )

    assert result.returncode == 1, result.stderr
    assert "compare-models" in result.stdout  # 도움말
    assert "모델 비교에 필요한 패키지를 가져올 수 없습니다" in result.stderr
    assert "`uv sync`" in result.stderr
    assert "Traceback" not in result.stderr
