from sqlalchemy.orm import Session

from app.models import Category, PoomsaeScore, Registration
from app.schemas import PoomsaeRankingEntryRead


def record_poomsae_score(db: Session, registration_id: int, score: float, username: str) -> PoomsaeScore:
    raise NotImplementedError("0.14.0: cargar el puntaje de poomsae")


def correct_poomsae_score(db: Session, registration_id: int, score: float | None, username: str) -> Registration:
    raise NotImplementedError("0.14.0: corregir el puntaje de poomsae")


def require_all_poomsae_scores(db: Session, tournament_id: int) -> None:
    raise NotImplementedError("0.14.0: finish exige los puntajes de poomsae")


def poomsae_ranking(db: Session, category: Category) -> list[PoomsaeRankingEntryRead]:
    raise NotImplementedError("0.14.0: clasificación de poomsae")


def poomsae_medals(category: Category) -> tuple[int | None, int | None, int | None]:
    raise NotImplementedError("0.14.0: medallas de poomsae")
