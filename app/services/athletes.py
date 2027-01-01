import datetime
from collections.abc import Sequence
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import flush_or_raise_what_was_taken_meanwhile
from app.models import Account, Athlete, Category, Club, Registration, TournamentStatus
from app.schemas.athletes import AthleteCreate, AthleteRead, AthleteSavedRead, AthleteUpdate, MovedRegistration
from app.services.access import get_or_404, lock_tournament_or_404, not_found
from app.services.accounts import lock_account_with_room_for_one_more_athlete
from app.services.competing_club import ACCOUNT_CHANGES_IT_IN, ADMIN_CHANGES_IT_IN, change_competing_club
from app.services.eligibility import category_mismatch
from app.services.registrations import ACCOUNT_EDITS_IN, ADMIN_EDITS_IN, move_registration
from app.services.text_search import matching, normalized_name

FIELDS_THAT_AFFECT_CATEGORY = ("gender", "weight_kg", "grade", "birth_date")
FIELDS_THAT_NULL_CLEARS = ("ci", "height_cm")
CI_TAKEN_FOR_ADMIN = "Ya existe un atleta con ese CI"
CI_TAKEN_FOR_ACCOUNT = "Ya existe un atleta con ese CI. Pídele al organizador que lo vincule a tu cuenta"


def search_athletes(db: Session, query: str | None) -> Sequence[Athlete]:
    return matching(db.scalars(select(Athlete).order_by(Athlete.name)).all(), query, lambda a: (a.name, a.ci))


def list_athletes_of_account(db: Session, account: Account) -> Sequence[Athlete]:
    return db.scalars(select(Athlete).where(Athlete.account_id == account.id).order_by(Athlete.name)).all()


def similar_athlete_ids(db: Session, name: str, birth_date: datetime.date, ci: str | None, own_id: int) -> list[int]:
    same_birth_date = db.scalars(select(Athlete).where(Athlete.birth_date == birth_date).order_by(Athlete.id))
    return [
        other.id
        for other in same_birth_date
        if other.id != own_id and normalized_name(other.name) == normalized_name(name) and not (ci and other.ci)
    ]


def saved_athlete(
    db: Session, athlete: Athlete, moved: list[MovedRegistration] | None = None, withdrawn: list[int] | None = None
) -> AthleteSavedRead:
    return AthleteSavedRead(
        **AthleteRead.model_validate(athlete).model_dump(),
        similar_athlete_ids=similar_athlete_ids(db, athlete.name, athlete.birth_date, athlete.ci, athlete.id),
        moved_registrations=moved or [],
        withdrawn_category_ids=withdrawn or [],
    )


def _require_free_ci(db: Session, ci: str | None, own_id: int | None, account: Account | None) -> None:
    if ci and db.scalar(select(Athlete.id).where(Athlete.ci == ci, Athlete.id != own_id)) is not None:
        raise HTTPException(409, CI_TAKEN_FOR_ACCOUNT if account else CI_TAKEN_FOR_ADMIN)


def create_athlete(db: Session, payload: AthleteCreate, account: Account | None = None) -> Athlete:
    get_or_404(db, Club, payload.club_id)
    if account is not None:
        lock_account_with_room_for_one_more_athlete(db, account)
    _require_free_ci(db, payload.ci, None, account)
    athlete = Athlete(**payload.model_dump(), account_id=account.id if account else None)
    db.add(athlete)
    flush_or_raise_what_was_taken_meanwhile(db, lambda: _require_free_ci(db, payload.ci, None, account))
    return athlete


def update_athlete(
    db: Session, athlete: Athlete, payload: AthleteUpdate, confirm_withdrawal: bool, account: Account | None = None
) -> tuple[list[MovedRegistration], list[int]]:
    if payload.club_id is not None:
        get_or_404(db, Club, payload.club_id)
    _lock_its_tournaments_by_ascending_id_then_the_athlete(db, athlete)
    if account is not None and athlete.account_id != account.id:
        raise not_found(Athlete)
    changes = {
        field: value
        for field, value in payload.model_dump(exclude_unset=True).items()
        if value is not None or field in FIELDS_THAT_NULL_CLEARS
    }
    if payload.has_no_ci:
        changes["ci"] = None
    athlete_id = athlete.id
    _require_free_ci(db, changes.get("ci"), athlete_id, account)
    no_longer_fit, proposed = _registrations_that_no_longer_fit(athlete, changes, ACCOUNT_EDITS_IN if account else ADMIN_EDITS_IN)
    if no_longer_fit and not confirm_withdrawal:
        names = ", ".join(f"{r.category.name} ({r.category.tournament.name})" for r in no_longer_fit)
        raise HTTPException(
            409,
            f"Este cambio retira al atleta de: {names}. Hay que confirmar para continuar: pasa a la categoría "
            "de la misma modalidad del torneo donde encaje o, si no encaja en ninguna, se lo retira",
        )
    if changes.get("club_id", athlete.club_id) != athlete.club_id:
        change_competing_club(athlete, changes["club_id"], ACCOUNT_CHANGES_IT_IN if account else ADMIN_CHANGES_IT_IN)
    moved, withdrawn = _move_or_withdraw(db, no_longer_fit, proposed)
    for field, value in changes.items():
        setattr(athlete, field, value)
    flush_or_raise_what_was_taken_meanwhile(db, lambda: _require_free_ci(db, changes.get("ci"), athlete_id, account))
    return moved, withdrawn


def _lock_its_tournaments_by_ascending_id_then_the_athlete(db: Session, athlete: Athlete) -> None:
    for tournament_id in sorted({registration.tournament_id for registration in athlete.registrations}):
        lock_tournament_or_404(db, tournament_id)
    db.refresh(athlete, with_for_update=True)
    db.expire(athlete, ["registrations"])


def _registrations_that_no_longer_fit(
    athlete: Athlete, changes: dict, editable_in: tuple[TournamentStatus, ...]
) -> tuple[list[Registration], SimpleNamespace]:
    proposed = SimpleNamespace(**{field: changes.get(field, getattr(athlete, field)) for field in FIELDS_THAT_AFFECT_CATEGORY})
    if all(getattr(proposed, field) == getattr(athlete, field) for field in FIELDS_THAT_AFFECT_CATEGORY):
        return [], proposed
    no_longer_fit = []
    for registration in athlete.registrations:
        tournament = registration.category.tournament
        if category_mismatch(proposed, registration.category) is None:
            continue
        if tournament.status in editable_in:
            no_longer_fit.append(registration)
        elif tournament.status in (TournamentStatus.WEIGH_IN, TournamentStatus.IN_PROGRESS):
            raise HTTPException(
                409,
                "No se puede hacer este cambio: el atleta dejaría de encajar en su categoría "
                f"del torneo «{tournament.name}»",
            )
    return no_longer_fit, proposed


def _non_festival_first_then_by_id(category: Category) -> tuple[bool, int]:
    return (category.is_festival, category.id)


def _move_or_withdraw(
    db: Session, registrations: list[Registration], proposed: SimpleNamespace
) -> tuple[list[MovedRegistration], list[int]]:
    moved, withdrawn = [], []
    for registration in registrations:
        same_modality = [c for c in registration.category.tournament.categories if c.discipline == registration.category.discipline]
        fitting = [category for category in same_modality if category_mismatch(proposed, category) is None]
        new_category = min(fitting, key=_non_festival_first_then_by_id, default=None)
        if new_category is None:
            withdrawn.append(registration.category_id)
            db.delete(registration)
            continue
        move_registration(registration, new_category)
        moved.append(MovedRegistration(registration_id=registration.id, category_id=new_category.id))
    return moved, withdrawn
