from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import commit_or_raise_what_was_taken_meanwhile
from app.models import Account, Athlete, TournamentStatus
from app.schemas import AthleteRead, AthleteSavedRead, AthleteUpdate, MovedRegistration
from app.services.athlete_duplicates import similar_athlete_ids
from app.services.eligibility import category_mismatch
from app.services.registration_rules import move_registration
from app.services.tournament_access import ADMIN_CORRECTION_STATUSES, lock_tournament_or_404

FIELDS_THAT_AFFECT_CATEGORY = ("gender", "weight_kg", "grade", "birth_date")
CI_TAKEN_FOR_ADMIN = "Ya existe un atleta con ese CI"


def ensure_ci_is_free(db: Session, ci: str | None, athlete_id: int | None, detail: str) -> None:
    if not ci:
        return
    query = select(Athlete).where(Athlete.ci == ci)
    if athlete_id is not None:
        query = query.where(Athlete.id != athlete_id)
    if db.scalar(query):
        raise HTTPException(status_code=409, detail=detail)


def saved_athlete(db: Session, athlete: Athlete, outcome: dict | None = None) -> AthleteSavedRead:
    similar = similar_athlete_ids(db, athlete.name, athlete.birth_date, athlete.ci, exclude_id=athlete.id)
    outcome = outcome or {"moved": [], "withdrawn": []}
    return AthleteSavedRead(
        **AthleteRead.model_validate(athlete).model_dump(),
        similar_athlete_ids=similar,
        moved_registrations=outcome["moved"],
        withdrawn_category_ids=outcome["withdrawn"],
    )


def _non_festival_first_then_by_id(category) -> tuple[bool, int]:
    return (category.is_festival, category.id)


def withdraw_registrations_that_no_longer_fit(
    db: Session, athlete: Athlete, changes: dict, confirmed: bool, is_admin: bool = False
) -> dict:
    outcome = {"moved": [], "withdrawn": []}
    can_withdraw = ADMIN_CORRECTION_STATUSES if is_admin else (TournamentStatus.REGISTRATION_OPEN,)
    proposed = SimpleNamespace(**{field: changes.get(field, getattr(athlete, field)) for field in FIELDS_THAT_AFFECT_CATEGORY})
    if all(getattr(proposed, field) == getattr(athlete, field) for field in FIELDS_THAT_AFFECT_CATEGORY):
        return outcome

    no_longer_fit = []
    for registration in athlete.registrations:
        tournament = registration.category.tournament
        if category_mismatch(proposed, registration.category) is None:
            continue
        if tournament.status in can_withdraw:
            no_longer_fit.append(registration)
        elif tournament.status in (TournamentStatus.WEIGH_IN, TournamentStatus.IN_PROGRESS):
            raise HTTPException(
                status_code=409,
                detail="No se puede hacer este cambio: el atleta dejaría de encajar en su categoría "
                f"del torneo «{tournament.name}»",
            )
    if not no_longer_fit:
        return outcome
    if not confirmed:
        names = ", ".join(f"{r.category.name} ({r.category.tournament.name})" for r in no_longer_fit)
        raise HTTPException(
            status_code=409,
            detail=f"Este cambio retira al atleta de: {names}. Hay que confirmar para continuar: pasa a la categoría "
            "de la misma modalidad del torneo donde encaje o, si no encaja en ninguna, se lo retira",
        )
    for registration in no_longer_fit:
        same_modality = [c for c in registration.category.tournament.categories if c.discipline == registration.category.discipline]
        fitting = [c for c in same_modality if category_mismatch(proposed, c) is None]
        new_category = min(fitting, key=_non_festival_first_then_by_id, default=None)
        if new_category is None:
            outcome["withdrawn"].append(registration.category_id)
            db.delete(registration)
            continue
        move_registration(registration, new_category)
        outcome["moved"].append(MovedRegistration(registration_id=registration.id, category_id=new_category.id))
    return outcome


def _lock_its_tournaments_by_ascending_id_then_the_athlete(db: Session, athlete: Athlete) -> None:
    for tournament_id in sorted({r.category.tournament_id for r in athlete.registrations}):
        lock_tournament_or_404(db, tournament_id)
    db.refresh(athlete, with_for_update=True)
    db.expire(athlete, ["registrations"])


def apply_athlete_update(
    db: Session,
    athlete: Athlete,
    payload: AthleteUpdate,
    confirm_withdrawal: bool,
    ci_taken_detail: str,
    account: Account | None = None,
) -> dict:
    _lock_its_tournaments_by_ascending_id_then_the_athlete(db, athlete)
    if account is not None and athlete.account_id != account.id:
        raise HTTPException(status_code=404, detail="Atleta no encontrado")
    changes = {
        field: value
        for field, value in payload.model_dump(exclude_unset=True).items()
        if value is not None or field in ("ci", "height_cm")
    }
    ensure_ci_is_free(db, changes.get("ci"), athlete.id, ci_taken_detail)
    outcome = withdraw_registrations_that_no_longer_fit(db, athlete, changes, confirm_withdrawal, is_admin=account is None)
    athlete_id = athlete.id
    for field, value in changes.items():
        setattr(athlete, field, value)
    commit_or_raise_what_was_taken_meanwhile(db, lambda: ensure_ci_is_free(db, changes.get("ci"), athlete_id, ci_taken_detail))
    db.refresh(athlete)
    return outcome
