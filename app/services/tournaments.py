from collections.abc import Sequence
from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.models import FINAL_MATCH_STATUSES, Bracket, Category, Registration, Tournament, TournamentStatus
from app.schemas.tournaments import TournamentCreate, TournamentUpdate
from app.services.access import VISIBLE_TO_PUBLIC, lock_tournament_or_404, require_status, sent_changes
from app.services.areas import add_default_areas
from app.services.brackets import generate_bracket
from app.services.category_structure import add_default_structure, sync_categories
from app.services.poomsae import require_all_poomsae_scores
from app.services.queue import distribute_matches
from app.services.weigh_in import close_weigh_in

BEFORE_WEIGH_IN = (TournamentStatus.DRAFT, TournamentStatus.REGISTRATION_OPEN)
BEFORE_START = (*BEFORE_WEIGH_IN, TournamentStatus.WEIGH_IN)


def list_tournaments(db: Session, is_admin: bool) -> Sequence[Tournament]:
    query = select(Tournament).order_by(Tournament.date.desc())
    return db.scalars(query if is_admin else query.where(VISIBLE_TO_PUBLIC)).all()


def create_tournament(db: Session, payload: TournamentCreate) -> Tournament:
    tournament = Tournament(**payload.model_dump())
    db.add(tournament)
    add_default_structure(tournament)
    add_default_areas(tournament)
    sync_categories(db, tournament)
    return tournament


def update_tournament(db: Session, tournament_id: int, payload: TournamentUpdate) -> Tournament:
    tournament = lock_tournament_or_404(db, tournament_id)
    changes = sent_changes(payload, nullable=("registration_deadline", "matches_start_at"))
    if any(field.startswith("points_") for field in changes):
        require_status(tournament, TournamentStatus.DRAFT, "Los puntos del ranking solo se cambian con el torneo en preparación")
    if "date" in changes:
        _require_same_year_if_there_are_registrations(db, tournament, changes["date"])
    if "match_duration_minutes" in changes:
        require_status(tournament, TournamentStatus.DRAFT, "La duración de los combates solo se cambia con el torneo en preparación")
    if "correction_window_minutes" in changes:
        require_status(tournament, TournamentStatus.DRAFT, "El plazo para corregir combates solo se cambia con el torneo en preparación")
    if "matches_start_at" in changes:
        require_status(tournament, BEFORE_START, "La hora de inicio de los combates solo se cambia antes de iniciar el torneo")
        changes["matches_start_at"] = _naive_utc(changes["matches_start_at"])
    if "registration_deadline" in changes:
        _require_valid_deadline(tournament, changes["registration_deadline"])
        changes["registration_deadline"] = _naive_utc(changes["registration_deadline"])
    if changes.keys() & {"date", "registration_deadline"}:
        _require_deadline_before_tournament_day(tournament, changes)
    for field, value in changes.items():
        setattr(tournament, field, value)
    return tournament


def _naive_utc(moment: datetime | None) -> datetime | None:
    return moment and moment.astimezone(timezone.utc).replace(tzinfo=None)


def _require_same_year_if_there_are_registrations(db: Session, tournament: Tournament, new_date: date) -> None:
    if new_date.year == tournament.date.year:
        return
    if db.scalar(select(Registration.id).join(Category).where(Category.tournament_id == tournament.id).limit(1)):
        raise HTTPException(
            409,
            "Con atletas inscritos el torneo no puede pasar a otro año: la edad de cada uno se cuenta por el año del torneo",
        )


def _require_valid_deadline(tournament: Tournament, deadline: datetime | None) -> None:
    require_status(
        tournament,
        BEFORE_WEIGH_IN,
        "La fecha límite de inscripción solo se cambia en preparación o con las inscripciones abiertas",
    )
    if deadline is None and tournament.status == TournamentStatus.REGISTRATION_OPEN:
        raise HTTPException(422, "Con las inscripciones abiertas la fecha límite no puede quedar vacía")
    if deadline is not None and deadline <= clock.utc_now():
        raise HTTPException(422, "La fecha límite de inscripción debe ser futura")


def _require_deadline_before_tournament_day(tournament: Tournament, changes: dict) -> None:
    if tournament.status not in BEFORE_WEIGH_IN:
        return
    deadline = changes.get("registration_deadline", tournament.registration_deadline)
    day = changes.get("date", tournament.date)
    if deadline is not None and deadline.date() >= day:
        raise HTTPException(422, "La fecha límite de inscripción debe ser anterior al día del torneo (en UTC)")


def open_registration(db: Session, tournament_id: int) -> Tournament:
    tournament = lock_tournament_or_404(db, tournament_id)
    require_status(tournament, TournamentStatus.DRAFT, "Solo se pueden abrir las inscripciones de un torneo en preparación")
    deadline = tournament.registration_deadline
    if deadline is None or deadline <= clock.utc_now_naive():
        raise HTTPException(409, "Primero hay que fijar una fecha límite de inscripción futura")
    tournament.stored_status = TournamentStatus.REGISTRATION_OPEN
    return tournament


def close_registration(db: Session, tournament_id: int) -> Tournament:
    tournament = lock_tournament_or_404(db, tournament_id)
    require_status(tournament, TournamentStatus.REGISTRATION_OPEN, "Las inscripciones no están abiertas")
    tournament.registration_deadline = clock.utc_now_naive()
    return tournament


def start_tournament(db: Session, tournament_id: int) -> tuple[Tournament, list[dict]]:
    tournament = lock_tournament_or_404(db, tournament_id)
    require_status(tournament, BEFORE_START, "El torneo ya empezó")
    require_status(tournament, TournamentStatus.WEIGH_IN, "El torneo solo se inicia desde el pesaje")
    tournament.stored_status = TournamentStatus.IN_PROGRESS
    not_weighed_in = close_weigh_in(db, tournament.id)
    _write_weigh_in_statuses_the_draw_reads(db)
    for category in _categories_with_a_bracket(db, tournament):
        generate_bracket(db, category)
    distribute_matches(db, tournament)
    return tournament, not_weighed_in


def _write_weigh_in_statuses_the_draw_reads(db: Session) -> None:
    db.flush()


def _categories_with_a_bracket(db: Session, tournament: Tournament) -> list[Category]:
    registrations = dict(
        db.execute(
            select(Registration.category_id, func.count())
            .join(Category)
            .where(Category.tournament_id == tournament.id)
            .group_by(Registration.category_id)
        ).all()
    )
    return [
        category
        for category in sorted(tournament.categories, key=lambda c: c.id)
        if not category.is_festival and not category.is_poomsae and registrations.get(category.id, 0) >= 2
    ]


def finish_tournament(db: Session, tournament_id: int) -> Tournament:
    tournament = lock_tournament_or_404(db, tournament_id)
    require_status(tournament, TournamentStatus.IN_PROGRESS, "Solo se puede finalizar un torneo en curso")
    pending = [c.name for c in tournament.categories if _has_matches_to_play(c.bracket)]
    pending += [bracket.name for bracket in tournament.exhibition_brackets if _has_matches_to_play(bracket)]
    if pending:
        raise HTTPException(409, f"Quedan combates por jugar en: {', '.join(pending)}")
    require_all_poomsae_scores(db, tournament.id)
    tournament.stored_status = TournamentStatus.FINISHED
    return tournament


def _has_matches_to_play(bracket: Bracket | None) -> bool:
    return bracket is not None and any(match.status not in FINAL_MATCH_STATUSES for match in bracket.matches)
