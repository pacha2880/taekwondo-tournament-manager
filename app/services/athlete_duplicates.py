import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Athlete
from app.services.athlete_search import fold


def normalized_name(name: str) -> str:
    return " ".join(fold(name).split())


def similar_athlete_ids(
    db: Session, name: str, birth_date: datetime.date, ci: str | None = None, exclude_id: int | None = None
) -> list[int]:
    wanted = normalized_name(name)
    same_birth_date = db.scalars(select(Athlete).where(Athlete.birth_date == birth_date).order_by(Athlete.id))
    return [
        other.id
        for other in same_birth_date
        if other.id != exclude_id and normalized_name(other.name) == wanted and not (ci and other.ci)
    ]
