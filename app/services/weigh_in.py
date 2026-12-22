from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, Registration, TournamentStatus, WeighInStatus
from app.services.access import lock_and_reread_or_404, require_status
from app.services.eligibility import weight_mismatch

DISQUALIFIED_STATUSES = (WeighInStatus.DISQUALIFIED, WeighInStatus.NO_SHOW)
UNDECIDED_STATUSES = (WeighInStatus.FAILED_FIRST, WeighInStatus.SECOND_ALLOWED)
STATUS_TEXT = {
    WeighInStatus.PENDING: "todavía no se pesó",
    WeighInStatus.FAILED_FIRST: "no entró en el primer pesaje y espera la decisión",
    WeighInStatus.SECOND_ALLOWED: "tiene habilitado el segundo pesaje",
    WeighInStatus.CLEARED: "ya está habilitado",
    WeighInStatus.DISQUALIFIED: "ya está descalificado",
    WeighInStatus.NO_SHOW: "no se presentó",
}


def initial_status(category: Category) -> WeighInStatus:
    return WeighInStatus.NOT_REQUIRED if category.is_festival or category.is_poomsae else WeighInStatus.PENDING


def public_status(status: WeighInStatus) -> WeighInStatus:
    return WeighInStatus.PENDING if status in UNDECIDED_STATUSES else status


def _lock_registration_in_weigh_in(db: Session, registration_id: int, *allowed: WeighInStatus) -> Registration:
    registration, tournament = lock_and_reread_or_404(db, Registration, registration_id, with_for_update=True)
    require_status(tournament, TournamentStatus.WEIGH_IN, "El pesaje solo se carga con el torneo en pesaje")
    status = registration.weigh_in_status
    if status == WeighInStatus.NOT_REQUIRED:
        raise HTTPException(409, "Esta inscripción no necesita pesaje")
    if allowed and status not in allowed:
        raise HTTPException(409, f"No se puede hacer esto: el atleta {STATUS_TEXT[status]}")
    return registration


def record_weight(db: Session, registration_id: int, weight_kg: float) -> Registration:
    registration = _lock_registration_in_weigh_in(db, registration_id, WeighInStatus.PENDING, WeighInStatus.SECOND_ALLOWED)
    fits = weight_mismatch(weight_kg, registration.category) is None
    if registration.weigh_in_status == WeighInStatus.PENDING:
        registration.first_weight_kg = weight_kg
        registration.weigh_in_status = WeighInStatus.CLEARED if fits else WeighInStatus.FAILED_FIRST
    else:
        registration.second_weight_kg = weight_kg
        registration.weigh_in_status = WeighInStatus.CLEARED if fits else WeighInStatus.DISQUALIFIED
    return registration


def decide_failed_weigh_in(db: Session, registration_id: int, decision: WeighInStatus) -> Registration:
    registration = _lock_registration_in_weigh_in(db, registration_id, WeighInStatus.FAILED_FIRST)
    registration.weigh_in_status = decision
    return registration


def clear_weigh_in(db: Session, registration_id: int) -> Registration:
    registration = _lock_registration_in_weigh_in(db, registration_id)
    registration.weigh_in_status = WeighInStatus.PENDING
    registration.first_weight_kg = registration.second_weight_kg = None
    return registration


def close_weigh_in(db: Session, tournament_id: int) -> list[dict]:
    not_weighed_in = []
    for registration in db.scalars(select(Registration).join(Category).where(Category.tournament_id == tournament_id)).all():
        if registration.weigh_in_status == WeighInStatus.PENDING:
            registration.weigh_in_status = WeighInStatus.NO_SHOW
            not_weighed_in.append(
                {
                    "registration_id": registration.id,
                    "athlete_id": registration.athlete_id,
                    "name": registration.athlete.name,
                    "club": registration.athlete.club.name,
                    "category_id": registration.category_id,
                    "category_name": registration.category.name,
                }
            )
        elif registration.weigh_in_status in UNDECIDED_STATUSES:
            registration.weigh_in_status = WeighInStatus.DISQUALIFIED
    return sorted(not_weighed_in, key=lambda row: (row["category_name"], row["name"], row["registration_id"]))
