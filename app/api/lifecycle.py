from collections.abc import Callable

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app import clock
from app.models import FINAL_MATCH_STATUSES, Bracket, Tournament, TournamentStatus
from app.services.tournament_access import (  # noqa: F401
    ADMIN_CORRECTION_STATUSES,
    get_visible_tournament_or_404,
    is_hidden_from_public,
    require_tournament_status,
)

VISIBLE_TO_PUBLIC = Tournament.stored_status != TournamentStatus.DRAFT


_FROM_WEIGH_IN_ON = (TournamentStatus.WEIGH_IN, TournamentStatus.IN_PROGRESS, TournamentStatus.FINISHED)


def registrants_are_public(tournament: Tournament) -> bool:
    return tournament.status in _FROM_WEIGH_IN_ON


def require_registration_deadline_in_the_future(tournament: Tournament) -> None:
    deadline = tournament.registration_deadline
    if deadline is None or deadline <= clock.utc_now_naive():
        raise HTTPException(status_code=409, detail="Primero hay que fijar una fecha límite de inscripción futura")


def _has_matches_to_play(bracket: Bracket | None) -> bool:
    return bracket is not None and any(match.status not in FINAL_MATCH_STATUSES for match in bracket.matches)


def require_all_matches_played(tournament: Tournament) -> None:
    pending = [c.name for c in tournament.categories if _has_matches_to_play(c.bracket)]
    pending += [bracket.name for bracket in tournament.exhibition_brackets if _has_matches_to_play(bracket)]
    if pending:
        raise HTTPException(status_code=409, detail=f"Quedan combates por jugar en: {', '.join(pending)}")


def _allowed_in(required: TournamentStatus | tuple[TournamentStatus, ...], detail: str) -> Callable[[Tournament], None]:
    def require(tournament: Tournament) -> None:
        require_tournament_status(tournament, required, detail)

    return require


require_results_known = _allowed_in(
    (TournamentStatus.IN_PROGRESS, TournamentStatus.FINISHED), "Los resultados se conocen desde que empieza el torneo"
)
require_in_progress_for_exhibition = _allowed_in(
    TournamentStatus.IN_PROGRESS, "Las llaves de exhibición solo se arman y se borran con el torneo en curso"
)
require_in_progress_for_queue = _allowed_in(
    TournamentStatus.IN_PROGRESS, "La cola solo se mueve y se reordena con el torneo en curso"
)
require_not_started_for_matches_start = _allowed_in(
    (TournamentStatus.DRAFT, TournamentStatus.REGISTRATION_OPEN, TournamentStatus.WEIGH_IN),
    "La hora de inicio de los combates solo se cambia antes de iniciar el torneo",
)
require_draft_for_match_duration = _allowed_in(
    TournamentStatus.DRAFT, "La duración de los combates solo se cambia con el torneo en preparación"
)
require_draft_for_correction_window = _allowed_in(
    TournamentStatus.DRAFT, "El plazo para corregir combates solo se cambia con el torneo en preparación"
)
require_draft_for_ranking_points = _allowed_in(
    TournamentStatus.DRAFT, "Los puntos del ranking solo se cambian con el torneo en preparación"
)


def tournament_with_results_or_404(db: Session, tournament_id: int, is_admin: bool = True) -> Tournament:
    tournament = get_visible_tournament_or_404(db, tournament_id, is_admin)
    require_results_known(tournament)
    return tournament
