from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload
from pydantic import BaseModel
from app.auth import is_admin_request
from app.database import get_db
from app.main import app
from app.models import Bracket, Category, Match, MatchStatus, Registration, Tournament, Athlete
from app.services import brackets, categories, registrations
from app.services.access import get_visible_or_404, require_public_registrants


class CategoryProgressRead(BaseModel):
    category_id: int
    registrants: int
    matches: int | None = None
    pending_matches: int | None = None
    athletes: int | None = None


@app.get("/api/v1/tournaments/{tournament_id}/progress", response_model=list[CategoryProgressRead])
def tournament_progress(tournament_id: int, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    require_public_registrants(get_visible_or_404(db, Tournament, tournament_id, is_admin), is_admin)
    registered = db.execute(
        select(Registration.category_id, func.count()).join(Category).where(Category.tournament_id == tournament_id)
        .group_by(Registration.category_id).order_by(Registration.category_id)
    ).all()
    matches: dict[int, list] = {}
    for match in db.execute(
        select(Bracket.category_id, Match.status, Match.athlete_red_id, Match.athlete_blue_id)
        .join(Match).where(Bracket.tournament_id == tournament_id)
    ):
        matches.setdefault(match.category_id, []).append(match)
    return [_progress(category_id, count, matches.get(category_id)) for category_id, count in registered]


NOT_FOUGHT = (MatchStatus.BYE, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST)


def _progress(category_id: int, registrants: int, matches: list | None) -> CategoryProgressRead:
    read = CategoryProgressRead(category_id=category_id, registrants=registrants)
    if matches:
        read.matches = sum(m.status not in NOT_FOUGHT for m in matches)
        read.pending_matches = sum(m.status == MatchStatus.PENDING for m in matches)
        read.athletes = len({a for m in matches for a in (m.athlete_red_id, m.athlete_blue_id) if a is not None})
    return read


def cargas_juntas(llave=True):
    original = registrations._select_registrations
    registrations._select_registrations = lambda t: original(t).options(joinedload(Registration.athlete).joinedload(Athlete.club))

    if not llave:
        return

    def with_rounds(db, category_id):
        found = db.scalar(select(Bracket).where(Bracket.category_id == category_id).options(selectinload(Bracket.matches).selectinload(Match.round_scores)))
        if found is None:
            raise brackets.HTTPException(404, "Esta categoría todavía no tiene una llave")
        return found
    brackets.bracket_of_category_or_404 = with_rounds
    import app.api.brackets as router
    if hasattr(router, "bracket_of_category_or_404"):
        router.bracket_of_category_or_404 = with_rounds
