"""Premiación y acta (tablas «Premiación» y «Datos para el acta» de la 0.12.0 en docs/BACKLOG.md).

Los lugares 1, 2 y 3 salen de `category_medals` (`app/services/results.py`), así que siempre coinciden con el podio; el
resto, de la ronda donde cada uno quedó eliminado. El podio y el ranking no cambian. Las llaves de exhibición no
entran. Cada función hace flush, no commit: lo hace quien llama.
"""

from sqlalchemy.orm import Session

from app.models import Category, Registration, Tournament
from app.schemas import AwardPlaceRead, ScoresheetRead


def competitor_places(db: Session, tournament: Tournament) -> list[AwardPlaceRead]:
    """Una fila por inscripción, por categoría (orden de `GET /categories`) y lugar.

    En una llave de R rondas en total (`bracket_rounds`), quien pierde en la ronda r antes de semifinales queda
    `2^(R-r)+1`–`2^(R-r+1)`; quien perdió una semifinal, 3–4 hasta que se define la final; quien sigue compitiendo, los
    descalificados del pesaje y Festival, lugar nulo.
    """
    raise NotImplementedError


def set_award_delivered(db: Session, registration: Registration, delivered: bool, by: str) -> None:
    """Marca (o desmarca) que el competidor recibió lo suyo, con la hora del servidor y quién. 409 si todavía no tiene
    lugar (sigue compitiendo o quedó descalificado en el pesaje), salvo en Festival. Marcar dos veces no cambia nada."""
    raise NotImplementedError


def category_scoresheet(db: Session, category: Category) -> ScoresheetRead:
    """Datos del acta de la categoría: torneo, área, combates con rounds, ganador y motivo, y los lugares. Sin CI,
    fecha de nacimiento ni peso."""
    raise NotImplementedError
