from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TypeVar

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.database import commit_or_raise_what_was_taken_meanwhile
from app.models import Tournament
from app.services.tournament_access import lock_tournament_or_404

Row = TypeVar("Row")


def get_or_404(db: Session, model: type[Row], row_id: int, detail: str, **options) -> Row:
    row = db.get(model, row_id, **options)
    if row is None:
        raise HTTPException(status_code=404, detail=detail)
    return row


def lock_and_reread_or_404(
    db: Session, model: type[Row], row_id: int, detail: str, tournament_id_of: Callable[[Row], int], **options
) -> tuple[Row, Tournament]:
    row_before_lock = get_or_404(db, model, row_id, detail)
    tournament = lock_tournament_or_404(db, tournament_id_of(row_before_lock))
    row_as_of_lock = get_or_404(db, model, row_id, detail, populate_existing=True, **options)
    return row_as_of_lock, tournament


def commit_and_refresh(db: Session, row: Row, recheck_what_must_be_free: Callable[[], None] | None = None) -> Row:
    if recheck_what_must_be_free is None:
        db.commit()
    else:
        commit_or_raise_what_was_taken_meanwhile(db, recheck_what_must_be_free)
    db.refresh(row)
    return row


def reject_emptied(changes: dict, nullable: tuple[str, ...] = ()) -> None:
    emptied = [field for field, value in changes.items() if value is None and field not in nullable]
    if emptied:
        raise HTTPException(status_code=422, detail=f"Estos campos no pueden quedar vacíos: {', '.join(emptied)}")


@contextmanager
def errors_as_http(status_by_error: dict[type[Exception], int]) -> Iterator[None]:
    try:
        yield
    except tuple(status_by_error) as exc:
        status = next(code for error, code in status_by_error.items() if isinstance(exc, error))
        raise HTTPException(status_code=status, detail=str(exc)) from exc
