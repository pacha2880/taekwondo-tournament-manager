from collections.abc import Sequence

from sqlalchemy import exists, select
from sqlalchemy.orm import Session, selectinload

from app.models import Athlete, Category, Discipline, Gender, Registration, Tournament
from app.services.access import VISIBLE_TO_PUBLIC, get_or_404, require_public_registrants
from app.services.eligibility import category_mismatch

CATEGORY_READ_OPTIONS = (
    selectinload(Category.bracket), selectinload(Category.grade_group), selectinload(Category.age_division)
)


def list_categories(
    db: Session,
    is_admin: bool,
    tournament_id: int | None,
    grade_group_id: int | None,
    gender: Gender | None,
    discipline: Discipline | None,
    has_registrants: bool | None,
) -> Sequence[Category]:
    if has_registrants is not None:
        tournament = db.get(Tournament, tournament_id) if tournament_id is not None else None
        require_public_registrants(tournament, is_admin)
    query = select(Category).options(*CATEGORY_READ_OPTIONS).order_by(Category.id)
    if not is_admin:
        query = query.where(Category.tournament.has(VISIBLE_TO_PUBLIC))
    if tournament_id is not None:
        query = query.where(Category.tournament_id == tournament_id)
    if grade_group_id is not None:
        query = query.where(Category.grade_group_id == grade_group_id)
    if gender is not None:
        query = query.where(Category.gender == gender)
    if discipline is not None:
        query = query.where(Category.discipline == discipline)
    if has_registrants is not None:
        has_any = exists().where(Registration.category_id == Category.id)
        query = query.where(has_any if has_registrants else ~has_any)
    return db.scalars(query).all()


def eligible_categories(db: Session, athlete: Athlete, tournament_id: int) -> list[Category]:
    categories = db.scalars(
        select(Category).options(*CATEGORY_READ_OPTIONS).where(Category.tournament_id == tournament_id).order_by(Category.id)
    )
    return [category for category in categories if category_mismatch(athlete, category) is None]


def eligible_athletes(db: Session, category_id: int) -> list[Athlete]:
    category = get_or_404(db, Category, category_id)
    athletes = db.scalars(select(Athlete).order_by(Athlete.name))
    return [athlete for athlete in athletes if category_mismatch(athlete, category) is None]
