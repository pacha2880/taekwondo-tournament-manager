from collections import Counter

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Athlete, Bracket, Tournament, TournamentStatus
from app.schemas.matches import ExhibitionBracketCreate
from app.schemas.results import ExhibitionCandidateRead
from app.services.access import (
    area_of_tournament_or_422,
    get_visible_or_404,
    lock_and_reread_or_404,
    lock_tournament_or_404,
    not_found,
    require_status,
)
from app.services.brackets import generate_exhibition_bracket
from app.services.queue import enqueue_exhibition, renumber_queues
from app.services.results import category_medals, load_categories, podium_athletes

NOT_IN_PROGRESS = "Las llaves de exhibición solo se arman y se borran con el torneo en curso"


def exhibition_candidates(db: Session, tournament: Tournament) -> list[ExhibitionCandidateRead]:
    champions = [(r.category, r.medals[0]) for r in category_medals(load_categories(db, tournament)) if r.without_fight]
    in_brackets = Counter(
        athlete_id
        for bracket in tournament.exhibition_brackets
        for match in bracket.matches
        if match.round_number == 1
        for athlete_id in (match.athlete_red_id, match.athlete_blue_id)
        if athlete_id is not None
    )
    athletes = podium_athletes(db, tournament.id, {athlete_id for _, athlete_id in champions})
    return [
        ExhibitionCandidateRead(
            **athletes[athlete_id].model_dump(),
            category_id=category.id,
            category_name=category.name,
            exhibition_brackets=in_brackets[athlete_id],
        )
        for category, athlete_id in champions
    ]


def get_exhibition_bracket_or_404(db: Session, bracket_id: int, is_admin: bool) -> Bracket:
    bracket = get_visible_or_404(db, Bracket, bracket_id, is_admin)
    _require_exhibition(bracket)
    return bracket


def _require_exhibition(bracket: Bracket) -> None:
    if bracket.category_id is not None:
        raise not_found(Bracket)


def create_exhibition_bracket(db: Session, tournament_id: int, payload: ExhibitionBracketCreate) -> Bracket:
    tournament = lock_tournament_or_404(db, tournament_id)
    require_status(tournament, TournamentStatus.IN_PROGRESS, NOT_IN_PROGRESS)
    _require_champions_without_fight(db, tournament, payload.athlete_ids)
    area = area_of_tournament_or_422(db, tournament, payload.area_id) if payload.area_id is not None else None
    bracket = generate_exhibition_bracket(db, tournament, payload.athlete_ids, payload.name)
    enqueue_exhibition(db, bracket, area)
    return bracket


def _require_champions_without_fight(db: Session, tournament: Tournament, athlete_ids: list[int]) -> None:
    champions = {candidate.id for candidate in exhibition_candidates(db, tournament)}
    not_champions = [athlete_id for athlete_id in athlete_ids if athlete_id not in champions]
    if not_champions:
        names = dict(db.execute(select(Athlete.id, Athlete.name).where(Athlete.id.in_(not_champions))).all())
        listed = ", ".join(names.get(athlete_id, str(athlete_id)) for athlete_id in not_champions)
        raise HTTPException(422, f"No son campeones sin pelea de este torneo: {listed}")


def delete_exhibition_bracket(db: Session, bracket_id: int) -> None:
    bracket, tournament = lock_and_reread_or_404(db, Bracket, bracket_id)
    _require_exhibition(bracket)
    require_status(tournament, TournamentStatus.IN_PROGRESS, NOT_IN_PROGRESS)
    if any(match.round_scores for match in bracket.matches):
        raise HTTPException(409, "La llave ya tiene rounds cargados: no se puede borrar")
    area_ids = {match.area_id for match in bracket.matches}
    db.delete(bracket)
    db.flush()
    renumber_queues(db, area_ids)
