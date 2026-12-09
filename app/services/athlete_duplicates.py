"""Aviso de atletas duplicados (tabla «Duplicados sin CI» de la 0.13.0 en docs/BACKLOG.md).

Parecido = mismo nombre normalizado (sin tildes, sin mayúsculas y sin espacios de más) y misma fecha de nacimiento; si
los dos tienen CI (distintos), no. Solo avisa: nunca bloquea el alta ni la edición.
"""

import datetime

from sqlalchemy.orm import Session


def normalized_name(name: str) -> str:
    """El nombre sin tildes, en minúsculas y con un solo espacio entre palabras."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def similar_athlete_ids(
    db: Session, name: str, birth_date: datetime.date, ci: str | None = None, exclude_id: int | None = None
) -> list[int]:
    """Ids de los atletas parecidos, de menor a mayor, sin contar `exclude_id` (el propio, al editar)."""
    raise NotImplementedError("0.13.0: carril de cuentas")
