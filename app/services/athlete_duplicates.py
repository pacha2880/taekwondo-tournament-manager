"""Aviso de atletas duplicados (tabla «Duplicados sin CI» de la 0.13.0 en docs/BACKLOG.md).

Parecido = mismo nombre normalizado (sin tildes, sin mayúsculas y sin espacios de más) y misma fecha de nacimiento; si
los dos tienen CI (distintos), no. Solo avisa: nunca bloquea el alta ni la edición.
"""

import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Athlete
from app.services.athlete_search import _fold


def normalized_name(name: str) -> str:
    """El nombre sin tildes, en minúsculas y con un solo espacio entre palabras."""
    return " ".join(_fold(name).split())


def similar_athlete_ids(
    db: Session, name: str, birth_date: datetime.date, ci: str | None = None, exclude_id: int | None = None
) -> list[int]:
    """Ids de los atletas parecidos, de menor a mayor, sin contar `exclude_id` (el propio, al editar)."""
    wanted = normalized_name(name)
    same_birth_date = db.scalars(select(Athlete).where(Athlete.birth_date == birth_date).order_by(Athlete.id))
    return [
        other.id
        for other in same_birth_date
        if other.id != exclude_id and normalized_name(other.name) == wanted and not (ci and other.ci)
    ]
