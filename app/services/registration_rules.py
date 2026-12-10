"""La regla de inscribir a un atleta en una categoría, una sola para `POST /registrations` (admin) y
`POST /account/registrations` (cuenta), y la de retirar la inscripción que hace la cuenta (tabla «Inscripción pública»
de la 0.13.0 en docs/BACKLOG.md)."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, Athlete, Category, Registration, TournamentStatus, WeighInStatus
from app.services.accounts import owned_registration_or_404
from app.services.eligibility import category_mismatch
from app.services.tournament_access import is_hidden_from_public, lock_tournament_or_404, require_tournament_status

NOT_OPEN = "Las inscripciones no están abiertas"


def register_athlete(db: Session, athlete: Athlete, category_id: int, by_account: Account | None = None) -> Registration:
    """Inscribe y hace commit. Bloquea el torneo antes de revisar y relee con el bloqueo: dos inscripciones a la vez del
    mismo atleta dejan una sola. `by_account` (la cuenta que inscribe a un atleta suyo) se guarda en
    `registered_by_account_id` y, tras el bloqueo, se vuelve a comprobar que el atleta siga siendo suyo (`404`).
    Torneo no abierto `409`, no encaja `422`, ya inscrito en esa categoría o en otra del torneo `409`."""
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    tournament = lock_tournament_or_404(db, category.tournament_id)
    category = db.get(Category, category_id, populate_existing=True)  # con el torneo bloqueado
    if not category or (by_account is not None and is_hidden_from_public(tournament)):
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    db.refresh(athlete, with_for_update=True)  # torneo primero y atleta después, el mismo orden que `apply_athlete_update`
    if by_account is not None and athlete.account_id != by_account.id:
        raise HTTPException(status_code=404, detail="Atleta no encontrado")
    require_tournament_status(tournament, TournamentStatus.REGISTRATION_OPEN, NOT_OPEN)
    mismatch = category_mismatch(athlete, category)
    if mismatch:
        raise HTTPException(status_code=422, detail=mismatch)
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
        athlete_id=athlete.id, category_id=category_id, registered_by_account_id=by_account.id if by_account else None
    )
    if category.is_festival:
        registration.weigh_in_status = WeighInStatus.NOT_REQUIRED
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
