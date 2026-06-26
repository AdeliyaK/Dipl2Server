"""
SQLAlchemy engine + session фабрика.

`Base` се наследява от всички ORM модели; `get_db` е FastAPI dependency,
който дава session за заявка и го затваря накрая.
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# pool_pre_ping=True предпазва от "stale" връзки (напр. след рестарт на DB).
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    future=True,
)


class Base(DeclarativeBase):
    """Базов клас за всички ORM модели."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: отваря session за заявка и гарантирано го затваря."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
