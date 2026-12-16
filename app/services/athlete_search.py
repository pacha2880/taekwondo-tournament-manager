"""Búsqueda sin mayúsculas ni tildes, de atletas y de cuentas."""

import unicodedata
from collections.abc import Callable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Athlete


def fold(text: str) -> str:
    without_accents = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return without_accents.casefold()


def matching(items: Sequence, query: str | None, texts: Callable[..., tuple[str | None, ...]]) -> Sequence:
    """Los de `items` con `query` en alguno de sus `texts`, sin mayúsculas ni tildes; sin `query`, todos."""
    needle = fold((query or "").strip())
    if not needle:
        return items
    return [item for item in items if any(needle in fold(text or "") for text in texts(item))]


def search_athletes(db: Session, query: str | None) -> Sequence[Athlete]:
    return matching(db.scalars(select(Athlete).order_by(Athlete.name)).all(), query, lambda a: (a.name, a.ci))
