import os
from collections.abc import Callable

import anyio
from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

def normalize_database_url(url: str) -> str:
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = normalize_database_url(os.environ.get("DATABASE_URL", "sqlite:///./dev.db"))

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


REQUESTS_WITH_A_SESSION_AT_ONCE = 12
_session_turns = anyio.Semaphore(REQUESTS_WITH_A_SESSION_AT_ONCE)


class Base(DeclarativeBase):
    pass


def get_session_factory():
    return SessionLocal


async def wait_for_a_session_turn():
    async with _session_turns:
        yield


def get_db(_turn: None = Depends(wait_for_a_session_turn)):
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def commit_and_refresh(db: Session, row: Base) -> Base:
    db.commit()
    db.refresh(row)
    return row


def flush_or_raise_what_was_taken_meanwhile(db: Session, recheck_what_must_be_free: Callable[[], None]) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        recheck_what_must_be_free()
        raise
