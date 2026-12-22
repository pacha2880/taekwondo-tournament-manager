from typing import TypeVar

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models import (
    Account,
    Area,
    Athlete,
    Bracket,
    Category,
    Club,
    Match,
    Registration,
    TeamUser,
    Tournament,
    TournamentStatus,
)

Row = TypeVar("Row")

NOT_FOUND = {
    Account: "Cuenta no encontrada",
    Area: "Área no encontrada",
    Athlete: "Atleta no encontrado",
    Bracket: "Llave de exhibición no encontrada",
    Category: "Categoría no encontrada",
    Club: "Club no encontrado",
    Match: "Combate no encontrado",
    Registration: "Inscripción no encontrada",
    TeamUser: "Usuario no encontrado",
    Tournament: "Torneo no encontrado",
}
VISIBLE_TO_PUBLIC = Tournament.stored_status != TournamentStatus.DRAFT
STATUSES_WITH_RESULTS = (TournamentStatus.IN_PROGRESS, TournamentStatus.FINISHED)
STATUSES_WITH_PUBLIC_REGISTRANTS = (TournamentStatus.WEIGH_IN, *STATUSES_WITH_RESULTS)


def not_found(model: type) -> HTTPException:
    return HTTPException(404, NOT_FOUND[model])


def get_or_404(db: Session, model: type[Row], row_id: int, **options) -> Row:
    row = db.get(model, row_id, **options)
    if row is None:
        raise not_found(model)
    return row


def is_hidden_from_public(tournament: Tournament) -> bool:
    return tournament.stored_status == TournamentStatus.DRAFT


def get_visible_or_404(db: Session, model: type[Row], row_id: int, is_admin: bool) -> Row:
    row = get_or_404(db, model, row_id)
    if not is_admin and is_hidden_from_public(row if model is Tournament else row.tournament):
        raise not_found(model)
    return row


def lock_tournament_or_404(db: Session, tournament_id: int) -> Tournament:
    return get_or_404(db, Tournament, tournament_id, with_for_update=True)


def lock_and_reread_or_404(db: Session, model: type[Row], row_id: int, **options) -> tuple[Row, Tournament]:
    row_before_lock = get_or_404(db, model, row_id)
    tournament = lock_tournament_or_404(db, row_before_lock.tournament_id)
    row_as_of_lock = get_or_404(db, model, row_id, populate_existing=True, **options)
    return row_as_of_lock, tournament


def area_of_tournament_or_422(db: Session, tournament: Tournament, area_id: int) -> Area:
    area = db.get(Area, area_id)
    if area is None or area.tournament_id != tournament.id:
        raise HTTPException(422, "El área no existe en este torneo")
    return area


def require_status(tournament: Tournament, allowed: TournamentStatus | tuple[TournamentStatus, ...], detail: str) -> None:
    if tournament.status not in (allowed if isinstance(allowed, tuple) else (allowed,)):
        raise HTTPException(409, detail)


def require_results_known(tournament: Tournament) -> None:
    require_status(tournament, STATUSES_WITH_RESULTS, "Los resultados se conocen desde que empieza el torneo")


def get_tournament_with_results_or_404(db: Session, tournament_id: int, is_admin: bool = True) -> Tournament:
    tournament = get_visible_or_404(db, Tournament, tournament_id, is_admin)
    require_results_known(tournament)
    return tournament


def require_public_registrants(tournament: Tournament | None, is_admin: bool) -> None:
    if not is_admin and (tournament is None or tournament.status not in STATUSES_WITH_PUBLIC_REGISTRANTS):
        raise HTTPException(403, "La lista de inscritos se publica al cerrar las inscripciones")


def sent_changes(payload: BaseModel, nullable: tuple[str, ...] = ()) -> dict:
    changes = payload.model_dump(exclude_unset=True)
    emptied = [field for field, value in changes.items() if value is None and field not in nullable]
    if emptied:
        raise HTTPException(422, f"Estos campos no pueden quedar vacíos: {', '.join(emptied)}")
    return changes
