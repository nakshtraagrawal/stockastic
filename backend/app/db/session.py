from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AppState, Base
from app.settings import get_settings

_engine = None
_Session = None


def init_db(url: str | None = None):
    global _engine, _Session
    s = get_settings()
    url = url or s.database_url.replace("{mode}", s.data_mode)  # one database per data mode
    _engine = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(_engine)
    _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


@contextmanager
def session_scope() -> Session:
    if _Session is None:
        init_db()
    s = _Session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_state(s: Session, key: str, default: str | None = None) -> str | None:
    row = s.get(AppState, key)
    return row.value if row else default


def set_state(s: Session, key: str, value: str) -> None:
    row = s.get(AppState, key)
    if row:
        row.value = value
    else:
        s.add(AppState(key=key, value=value))
