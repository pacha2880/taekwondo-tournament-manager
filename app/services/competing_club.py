from collections.abc import Collection

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import Athlete, Category, Club, Registration, TournamentStatus

ADMIN_CHANGES_IT_IN = (TournamentStatus.REGISTRATION_OPEN, TournamentStatus.WEIGH_IN, TournamentStatus.IN_PROGRESS)
ACCOUNT_CHANGES_IT_IN = (TournamentStatus.REGISTRATION_OPEN,)


def _select_registrations_with_club(tournament_id: int, *columns) -> Select:
    return (
        select(Registration.athlete_id, *columns)
        .join(Category, Registration.category_id == Category.id)
        .join(Club, Registration.club_id == Club.id)
        .where(Category.tournament_id == tournament_id)
    )


def select_athletes_competing_for(club_id: int, tournament_id: int) -> Select:
    return _select_registrations_with_club(tournament_id).where(Registration.club_id == club_id)


def competing_clubs(db: Session, tournament_id: int, athlete_ids: Collection[int]) -> dict[int, Club]:
    rows = db.execute(_select_registrations_with_club(tournament_id, Club).where(Registration.athlete_id.in_(athlete_ids)))
    return dict(rows.all())


def club_to_register_with(db: Session, athlete: Athlete, tournament_id: int) -> int:
    club = competing_clubs(db, tournament_id, [athlete.id]).get(athlete.id)
    return club.id if club else athlete.club_id


def change_competing_club(athlete: Athlete, club_id: int, changes_in: tuple[TournamentStatus, ...]) -> None:
    for registration in athlete.registrations:
        if registration.category.tournament.status in changes_in:
            registration.club_id = club_id
