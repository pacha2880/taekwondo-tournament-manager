from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Tournament, TournamentStatus


ADMIN_CORRECTION_STATUSES = (TournamentStatus.REGISTRATION_OPEN, TournamentStatus.WEIGH_IN)


def is_hidden_from_public(tournament: Tournament) -> bool:
    return tournament.stored_status == TournamentStatus.DRAFT


def require_tournament_status(
    tournament: Tournament, required: TournamentStatus | tuple[TournamentStatus, ...], detail: str
) -> None:
    allowed = required if isinstance(required, tuple) else (required,)
    if tournament.status not in allowed:
        raise HTTPException(status_code=409, detail=detail)


def get_tournament_or_404(db: Session, tournament_id: int, lock: bool = False) -> Tournament:
    tournament = db.get(Tournament, tournament_id, with_for_update=lock)
    if not tournament:
        raise HTTPException(status_code=404, detail="Torneo no encontrado")
    return tournament


def lock_tournament_or_404(db: Session, tournament_id: int) -> Tournament:
    return get_tournament_or_404(db, tournament_id, lock=True)


def get_visible_tournament_or_404(db: Session, tournament_id: int, is_admin: bool) -> Tournament:
    tournament = get_tournament_or_404(db, tournament_id)
    if is_hidden_from_public(tournament) and not is_admin:
        raise HTTPException(status_code=404, detail="Torneo no encontrado")
    return tournament
