from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, Athlete, Category, Registration, TournamentStatus, WeighInStatus
from app.services.accounts import owned_registration_or_404
from app.services.eligibility import category_mismatch
from app.services.tournament_access import (
    ADMIN_CORRECTION_STATUSES,
    is_hidden_from_public,
    lock_tournament_or_404,
    require_tournament_status,
)

NOT_OPEN = "Las inscripciones no están abiertas"


def _registration_or_404(db: Session, registration_id: int, **options) -> Registration:
    registration = db.get(Registration, registration_id, **options)
    if not registration:
        raise HTTPException(status_code=404, detail="Inscripción no encontrada")
    return registration


def _category_or_404(db: Session, category_id: int, **options) -> Category:
    category = db.get(Category, category_id, **options)
    if not category:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    return category


def _require_fit(athlete, category: Category) -> None:
    mismatch = category_mismatch(athlete, category)
    if mismatch:
        raise HTTPException(status_code=422, detail=mismatch)


def initial_weigh_in_status(category: Category) -> WeighInStatus:
    return WeighInStatus.NOT_REQUIRED if category.is_festival or category.is_poomsae else WeighInStatus.PENDING


def move_registration(registration: Registration, category: Category) -> None:
    registration.category_id = category.id
    registration.first_weight_kg = registration.second_weight_kg = None
    registration.weigh_in_status = initial_weigh_in_status(category)


def _reread_category_now_that_its_tournament_is_locked(db: Session, category_id: int) -> Category | None:
    return db.get(Category, category_id, populate_existing=True)


def _lock_athlete_after_its_tournament(db: Session, athlete: Athlete) -> None:
    db.refresh(athlete, with_for_update=True)


def register_athlete(db: Session, athlete: Athlete, category_id: int, by_account: Account | None = None) -> Registration:
    category = _category_or_404(db, category_id)
    tournament = lock_tournament_or_404(db, category.tournament_id)
    category = _reread_category_now_that_its_tournament_is_locked(db, category_id)
    if not category or (by_account is not None and is_hidden_from_public(tournament)):
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    _lock_athlete_after_its_tournament(db, athlete)
    if by_account is not None and athlete.account_id != by_account.id:
        raise HTTPException(status_code=404, detail="Atleta no encontrado")
    require_tournament_status(
        tournament, TournamentStatus.REGISTRATION_OPEN if by_account else ADMIN_CORRECTION_STATUSES, NOT_OPEN
    )
    _require_fit(athlete, category)
    existing = db.scalar(
        select(Registration).where(Registration.athlete_id == athlete.id, Registration.category_id == category_id)
    )
    if existing:
        raise HTTPException(status_code=409, detail="El atleta ya está inscrito en esta categoría")
    other_in_same_modality = db.scalar(
        select(Registration)
        .join(Category, Registration.category_id == Category.id)
        .where(
            Registration.athlete_id == athlete.id,
            Category.tournament_id == category.tournament_id,
            Category.discipline == category.discipline,
        )
    )
    if other_in_same_modality:
        modality = "poomsae" if category.is_poomsae else "combate"
        raise HTTPException(status_code=409, detail=f"El atleta ya está inscrito en otra categoría de {modality} de este torneo")

    registration = Registration(
        athlete_id=athlete.id,
        category_id=category_id,
        registered_by_account_id=by_account.id if by_account else None,
        weigh_in_status=initial_weigh_in_status(category),
    )
    db.add(registration)
    db.commit()
    db.refresh(registration)
    return registration


def withdraw_registration_of_account(db: Session, account: Account, registration_id: int) -> None:
    registration_before_lock = owned_registration_or_404(db, account, registration_id)
    tournament = lock_tournament_or_404(db, registration_before_lock.category.tournament_id)
    registration = owned_registration_or_404(db, account, registration_id)
    require_tournament_status(tournament, TournamentStatus.REGISTRATION_OPEN, NOT_OPEN)
    db.delete(registration)
    db.commit()


def _not_found_if_deleted_while_waiting_for_the_lock(db: Session, registration_id: int) -> None:
    _registration_or_404(db, registration_id, populate_existing=True)


def withdraw_registration_as_admin(db: Session, registration_id: int) -> None:
    registration = _registration_or_404(db, registration_id)
    tournament = lock_tournament_or_404(db, registration.category.tournament_id)
    _not_found_if_deleted_while_waiting_for_the_lock(db, registration_id)
    require_tournament_status(tournament, ADMIN_CORRECTION_STATUSES, NOT_OPEN)
    db.delete(registration)
    db.commit()


def change_registration_category(db: Session, registration_id: int, category_id: int) -> Registration:
    registration = _registration_or_404(db, registration_id)
    tournament = lock_tournament_or_404(db, registration.category.tournament_id)
    registration = _registration_or_404(db, registration_id, populate_existing=True, with_for_update=True)
    require_tournament_status(tournament, ADMIN_CORRECTION_STATUSES, NOT_OPEN)
    category = _category_or_404(db, category_id)
    if category.tournament_id != tournament.id:
        raise HTTPException(status_code=422, detail="La categoría es de otro torneo")
    if category.id == registration.category_id:
        return registration
    if category.discipline != registration.category.discipline:
        raise HTTPException(status_code=422, detail="El cambio de categoría es dentro de la misma modalidad")
    db.refresh(registration.athlete, with_for_update=True)
    _require_fit(registration.athlete, category)
    move_registration(registration, category)
    db.commit()
    db.refresh(registration)
    return registration
