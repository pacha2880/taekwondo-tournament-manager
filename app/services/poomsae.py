"""Poomsae: puntaje final, clasificación y medallas de una categoría (tablas de la 0.14.0 en docs/BACKLOG.md).

Esqueleto: cada función falla hasta que la implemente su carril. Las categorías de poomsae se generan con las de
combate, en `app/services/category_structure.py`. No se reusan `Match` ni `RoundScore`: el resultado es `PoomsaeScore`.
"""

from sqlalchemy.orm import Session

from app.models import Category, PoomsaeScore
from app.schemas import PoomsaeRankingEntryRead


def record_poomsae_score(db: Session, registration_id: int, score: float, username: str) -> PoomsaeScore:
    """Carga o corrige (reemplaza) el puntaje de una inscripción de poomsae y hace flush. Bloquea el torneo antes de
    revisar: inexistente `404`, torneo fuera de `in_progress` `409`, inscripción de combate o puntaje igual al de otro
    competidor de la categoría `422`."""
    raise NotImplementedError("0.14.0: cargar el puntaje de poomsae")


def delete_poomsae_score(db: Session, registration_id: int) -> None:
    """Borra el puntaje de una inscripción y hace flush; mismas reglas que `record_poomsae_score`, y `404` sin puntaje."""
    raise NotImplementedError("0.14.0: borrar el puntaje de poomsae")


def poomsae_ranking(db: Session, category: Category) -> list[PoomsaeRankingEntryRead]:
    """Competidores de la categoría por puntaje, de mayor a menor, con su lugar; al final los sin puntaje, por nombre."""
    raise NotImplementedError("0.14.0: clasificación de poomsae")


def poomsae_medals(category: Category) -> tuple[int | None, int | None, int | None]:
    """Oro, plata y bronce (ids de atleta) con los puntajes cargados; el único inscrito necesita el mínimo de su grupo de
    grado para cada medalla. Las categorías tienen que venir con `registrations`, su `poomsae_score` y `grade_group`."""
    raise NotImplementedError("0.14.0: medallas de poomsae")
