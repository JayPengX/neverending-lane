import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.archive.store import Store  # noqa: E402
from engine.sim.seed import seed_town  # noqa: E402


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "world.db")
    seed_town(s)
    yield s
    s.close()
