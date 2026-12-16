"""Ayudas que comparten los routers: buscar o 404, releer con el torneo bloqueado, guardar y devolver, y traducir las
excepciones de los servicios a HTTP."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TypeVar

from fastapi import HTTPException
from sqlalchemy.orm import Session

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
    """La fila y su torneo, ya bloqueado (primero el torneo, siempre: en otro orden dos requests se esperarían uno al
    otro). La fila se vuelve a leer con el bloqueo: mientras esperaba, otro request pudo borrarla o cambiarla."""
    tournament = lock_tournament_or_404(db, tournament_id_of(get_or_404(db, model, row_id, detail)))
    return get_or_404(db, model, row_id, detail, populate_existing=True, **options), tournament


def commit_and_refresh(db: Session, row: Row) -> Row:
    db.commit()
    db.refresh(row)
    return row


def reject_emptied(changes: dict, nullable: tuple[str, ...] = ()) -> None:
    """Un `PATCH` no deja en `null` un campo obligatorio."""
    emptied = [field for field, value in changes.items() if value is None and field not in nullable]
    if emptied:
        raise HTTPException(status_code=422, detail=f"Estos campos no pueden quedar vacíos: {', '.join(emptied)}")


@contextmanager
def errors_as_http(status_by_error: dict[type[Exception], int]) -> Iterator[None]:
    """Traduce las excepciones de un servicio a su código HTTP, con el mensaje tal cual en `detail`."""
    try:
        yield
    except tuple(status_by_error) as exc:
        status = next(code for error, code in status_by_error.items() if isinstance(exc, error))
        raise HTTPException(status_code=status, detail=str(exc)) from exc
