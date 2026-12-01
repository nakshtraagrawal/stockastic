import os
import sys
from pathlib import Path

import pytest

os.environ["DATA_MODE"] = "mock"  # tests never touch live APIs, whatever .env says
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def db(tmp_path):
    from app.db import session
    session.init_db(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    from app.engine import broker
    with session.session_scope() as s:
        broker.reset(s)
    yield session
