import pytest

from chigis.compare.evaluate import Context
from tests.compare.support import make_context
from tests.risk import synthetic as syn


@pytest.fixture(scope="session")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> tuple[Context, syn.World]:
    return make_context(tmp_path_factory.mktemp("compare"))


@pytest.fixture(scope="session")
def context(prepared: tuple[Context, syn.World]) -> Context:
    return prepared[0]


@pytest.fixture(scope="session")
def world(prepared: tuple[Context, syn.World]) -> syn.World:
    return prepared[1]
