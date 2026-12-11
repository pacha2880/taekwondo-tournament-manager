"""Poomsae: puntaje final, clasificación y medallas de una categoría (tablas de la 0.14.0 en docs/BACKLOG.md).

Esqueleto: cada función falla hasta que la implemente su carril. Las categorías de poomsae se generan con las de
combate, en `app/services/category_structure.py`. No se reusan `Match` ni `RoundScore`: el resultado es `PoomsaeScore`.
"""

from sqlalchemy.orm import Session

from app.models import Category, PoomsaeScore, Registration
from app.schemas import PoomsaeRankingEntryRead


def record_poomsae_score(db: Session, registration_id: int, score: float, username: str) -> PoomsaeScore:
    """Carga el puntaje de una inscripción de poomsae, una vez, y hace flush. Bloquea el torneo antes de revisar:
    inexistente `404`, torneo fuera de `in_progress` o ya con puntaje `409`, inscripción de combate o puntaje igual al
    de otro competidor de la categoría `422`."""
    raise NotImplementedError("0.14.0: cargar el puntaje de poomsae")


def correct_poomsae_score(db: Session, registration_id: int, score: float | None, username: str) -> Registration:
    """Corrige (reemplaza; `None` lo borra) el puntaje, suma la fila de la bitácora y hace flush. Solo admin, dentro
    de `correction_window_minutes` desde `recorded_at`. Bloquea el torneo antes de revisar: inexistente `404`, torneo
    fuera de `in_progress`, sin puntaje o fuera de plazo `409`, inscripción de combate o empate `422`."""
    raise NotImplementedError("0.14.0: corregir el puntaje de poomsae")


def require_all_poomsae_scores(db: Session, tournament_id: int) -> None:
    """`409` si alguna categoría de poomsae del torneo tiene competidores sin puntaje (lo pide `finish`)."""
    raise NotImplementedError("0.14.0: finish exige los puntajes de poomsae")


def poomsae_ranking(db: Session, category: Category) -> list[PoomsaeRankingEntryRead]:
    """Competidores de la categoría por puntaje, de mayor a menor, con su lugar; al final los sin puntaje, por nombre."""
    raise NotImplementedError("0.14.0: clasificación de poomsae")


def poomsae_medals(category: Category) -> tuple[int | None, int | None, int | None]:
    """Oro, plata y bronce (ids de atleta) con los puntajes cargados; el único inscrito necesita el mínimo de su grupo de
    grado para cada medalla. Las categorías tienen que venir con `registrations`, su `poomsae_score` y `grade_group`."""
    raise NotImplementedError("0.14.0: medallas de poomsae")
