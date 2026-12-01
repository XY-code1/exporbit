from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def optimistic_revision(revision_column) -> dict:
    """Mapper args that make `revision` a real optimistic-locking column.

    Every ORM UPDATE/DELETE of the row carries `WHERE revision = <loaded value>`.
    If another transaction changed the row in between, zero rows match and
    SQLAlchemy raises `StaleDataError`, which the API maps to 409.

    `version_id_generator=False` keeps revision bumps explicit: services still
    set `revision = expected_revision + 1`, but a Python-side comparison is no
    longer the only guard (it raced under concurrency).
    """
    return {"version_id_col": revision_column, "version_id_generator": False}


engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session():
    with SessionLocal() as session:
        yield session
