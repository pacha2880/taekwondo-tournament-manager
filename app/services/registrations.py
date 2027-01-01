from collections.abc import Sequence

from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.models import Account, Athlete, Category, Club, Registration, TournamentStatus
from app.services.access import (
    get_or_404,
    is_hidden_from_public,
    lock_and_reread_or_404,
    lock_tournament_or_404,
    not_found,
    require_status,
)
from app.services.accounts import owned_registration_or_404
from app.services.categories import CATEGORY_READ_OPTIONS
from app.services.competing_club import club_to_register_with
from app.services.eligibility import require_fit
from app.services.weigh_in import initial_status, public_status

ADMIN_EDITS_IN = (TournamentStatus.REGISTRATION_OPEN, TournamentStatus.WEIGH_IN)
ACCOUNT_EDITS_IN = (TournamentStatus.REGISTRATION_OPEN,)
NOT_OPEN = "Las inscripciones no están abiertas"


def _select_registrations(tournament_id: int | None) -> Select:
    query = select(Registration).options(selectinload(Registration.category).options(*CATEGORY_READ_OPTIONS))
    if tournament_id is not None:
        query = query.join(Registration.category).where(Category.tournament_id == tournament_id)
    return query.order_by(Registration.id)


def list_registrations(db: Session, category_id: int | None, tournament_id: int | None) -> Sequence[Registration]:
    query = _select_registrations(tournament_id)
    if category_id is not None:
        query = query.where(Registration.category_id == category_id)
    return db.scalars(query).all()


def list_registrations_of_account(db: Session, account: Account, tournament_id: int | None) -> Sequence[Registration]:
    query = _select_registrations(tournament_id).join(Athlete, Registration.athlete_id == Athlete.id)
    return db.scalars(query.where(Athlete.account_id == account.id)).all()


def list_registrants(db: Session, category_id: int) -> list[dict]:
    rows = db.execute(
        select(Athlete.id.label("athlete_id"), Athlete.name.label("name"), Club.name.label("club"), Registration.weigh_in_status)
        .join(Registration, Registration.athlete_id == Athlete.id)
        .join(Club, Registration.club_id == Club.id)
        .where(Registration.category_id == category_id)
        .order_by(Athlete.name, Athlete.id)
    ).all()
    return [{**row._asdict(), "weigh_in_status": public_status(row.weigh_in_status)} for row in rows]


def _lock_athlete_after_its_tournament(db: Session, athlete: Athlete) -> None:
    db.refresh(athlete, with_for_update=True)


def register_athlete(db: Session, athlete: Athlete, category_id: int, by_account: Account | None = None) -> Registration:
    category, tournament = lock_and_reread_or_404(db, Category, category_id)
    if by_account is not None and is_hidden_from_public(tournament):
        raise not_found(Category)
    _lock_athlete_after_its_tournament(db, athlete)
    if by_account is not None and athlete.account_id != by_account.id:
        raise not_found(Athlete)
    require_status(tournament, ACCOUNT_EDITS_IN if by_account else ADMIN_EDITS_IN, NOT_OPEN)
    require_fit(athlete, category)
    _require_not_registered_in_the_modality(db, athlete, category)
    registration = Registration(
        athlete_id=athlete.id,
        category_id=category_id,
        club_id=club_to_register_with(db, athlete, tournament.id),
        registered_by_account_id=by_account.id if by_account else None,
        weigh_in_status=initial_status(category),
    )
    db.add(registration)
    return registration


def _require_not_registered_in_the_modality(db: Session, athlete: Athlete, category: Category) -> None:
    registered_in = db.scalars(
        select(Registration.category_id)
        .join(Category, Registration.category_id == Category.id)
        .where(
            Registration.athlete_id == athlete.id,
            Category.tournament_id == category.tournament_id,
            Category.discipline == category.discipline,
        )
    ).all()
    if category.id in registered_in:
        raise HTTPException(409, "El atleta ya está inscrito en esta categoría")
    if registered_in:
        modality = "poomsae" if category.is_poomsae else "combate"
        raise HTTPException(409, f"El atleta ya está inscrito en otra categoría de {modality} de este torneo")


def withdraw_registration_of_account(db: Session, account: Account, registration_id: int) -> None:
    registration_before_lock = owned_registration_or_404(db, account, registration_id)
    tournament = lock_tournament_or_404(db, registration_before_lock.tournament_id)
    registration = owned_registration_or_404(db, account, registration_id)
    require_status(tournament, ACCOUNT_EDITS_IN, NOT_OPEN)
    db.delete(registration)


def withdraw_registration(db: Session, registration_id: int) -> None:
    registration, tournament = lock_and_reread_or_404(db, Registration, registration_id)
    require_status(tournament, ADMIN_EDITS_IN, NOT_OPEN)
    db.delete(registration)


def move_registration(registration: Registration, category: Category) -> None:
    registration.category_id = category.id
    registration.first_weight_kg = registration.second_weight_kg = None
    registration.weigh_in_status = initial_status(category)


def change_category(db: Session, registration_id: int, category_id: int) -> Registration:
    registration, tournament = lock_and_reread_or_404(db, Registration, registration_id, with_for_update=True)
    require_status(tournament, ADMIN_EDITS_IN, NOT_OPEN)
    category = get_or_404(db, Category, category_id)
    if category.tournament_id != tournament.id:
        raise HTTPException(422, "La categoría es de otro torneo")
    if category.id == registration.category_id:
        return registration
    if category.discipline != registration.category.discipline:
        raise HTTPException(422, "El cambio de categoría es dentro de la misma modalidad")
    _lock_athlete_after_its_tournament(db, registration.athlete)
    require_fit(registration.athlete, category)
    move_registration(registration, category)
    return registration
