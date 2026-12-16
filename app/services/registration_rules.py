"""La regla de inscribir a un atleta en una categoría, una sola para `POST /registrations` (admin) y
`POST /account/registrations` (cuenta), y la de retirar la inscripción que hace la cuenta (tabla «Inscripción pública»
de la 0.13.0 en docs/BACKLOG.md)."""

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
    """Festival no se pesa; el resto empieza sin pesar."""
    return WeighInStatus.NOT_REQUIRED if category.is_festival else WeighInStatus.PENDING


def move_registration(registration: Registration, category: Category) -> None:
    """Pasa la inscripción a `category` con el pesaje de nuevo, sin pesos: el peso se juzga contra la categoría nueva."""
    registration.category_id = category.id
    registration.first_weight_kg = registration.second_weight_kg = None
    registration.weigh_in_status = initial_weigh_in_status(category)


def register_athlete(db: Session, athlete: Athlete, category_id: int, by_account: Account | None = None) -> Registration:
    """Inscribe y hace commit. Bloquea el torneo antes de revisar y relee con el bloqueo: dos inscripciones a la vez del
    mismo atleta dejan una sola. `by_account` (la cuenta que inscribe a un atleta suyo) se guarda en
    `registered_by_account_id` y, tras el bloqueo, se vuelve a comprobar que el atleta siga siendo suyo (`404`).
    Torneo no abierto `409` (el admin también inscribe en `weigh_in`), no encaja `422`, ya inscrito en esa categoría o en otra del torneo `409`."""
    category = _category_or_404(db, category_id)
    tournament = lock_tournament_or_404(db, category.tournament_id)
    category = db.get(Category, category_id, populate_existing=True)  # con el torneo bloqueado
    if not category or (by_account is not None and is_hidden_from_public(tournament)):
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    db.refresh(athlete, with_for_update=True)  # torneo primero y atleta después, el mismo orden que `apply_athlete_update`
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
    other_tournament_registration = db.scalar(
        select(Registration)
        .join(Category, Registration.category_id == Category.id)
        .where(Registration.athlete_id == athlete.id, Category.tournament_id == category.tournament_id)
    )
    if other_tournament_registration:
        raise HTTPException(status_code=409, detail="El atleta ya está inscrito en otra categoría de este torneo")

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
    """La cuenta retira la inscripción de un atleta suyo (aunque la haya hecho el organizador) y hace commit. Ajena o
    inexistente `404`; con el torneo fuera de `registration_open`, `409`: desde el pesaje retira solo el admin."""
    registration = owned_registration_or_404(db, account, registration_id)
    tournament = lock_tournament_or_404(db, registration.category.tournament_id)
    registration = owned_registration_or_404(db, account, registration_id)  # releída con el torneo bloqueado
    require_tournament_status(tournament, TournamentStatus.REGISTRATION_OPEN, NOT_OPEN)
    db.delete(registration)
    db.commit()


def withdraw_registration_as_admin(db: Session, registration_id: int) -> None:
    """El admin retira una inscripción con las inscripciones abiertas o en pesaje (con pesos o sin ellos) y hace commit."""
    registration = _registration_or_404(db, registration_id)
    tournament = lock_tournament_or_404(db, registration.category.tournament_id)
    _registration_or_404(db, registration_id, populate_existing=True)  # la borraron mientras esperaba el bloqueo
    require_tournament_status(tournament, ADMIN_CORRECTION_STATUSES, NOT_OPEN)
    db.delete(registration)
    db.commit()


def change_registration_category(db: Session, registration_id: int, category_id: int) -> Registration:
    """El admin pasa una inscripción a otra categoría del mismo torneo donde el atleta encaje, y hace commit. El pesaje
    vuelve a `pending` sin pesos (`not_required` en Festival): el peso se juzga contra la categoría nueva. Bloquea el
    torneo, después la inscripción (así un pesaje a la vez espera y no se pierde) y después el atleta."""
    registration = _registration_or_404(db, registration_id)
    tournament = lock_tournament_or_404(db, registration.category.tournament_id)
    registration = _registration_or_404(db, registration_id, populate_existing=True, with_for_update=True)
    require_tournament_status(tournament, ADMIN_CORRECTION_STATUSES, NOT_OPEN)
    category = _category_or_404(db, category_id)
    if category.tournament_id != tournament.id:
        raise HTTPException(status_code=422, detail="La categoría es de otro torneo")
    if category.id == registration.category_id:
        return registration
    db.refresh(registration.athlete, with_for_update=True)
    _require_fit(registration.athlete, category)
    move_registration(registration, category)
    db.commit()
    db.refresh(registration)
    return registration
