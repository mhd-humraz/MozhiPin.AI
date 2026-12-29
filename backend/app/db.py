from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import settings

engine = create_engine(settings.url, pool_pre_ping=True, hide_parameters=True)
Database = sessionmaker(engine, expire_on_commit=False)


def now():
    return datetime.now(UTC)


def db_session():
    with Database() as db:
        yield db
