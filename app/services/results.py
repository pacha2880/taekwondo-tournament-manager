"""Resultados de un torneo: el podio de cada categoría, a partir de sus llaves."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Athlete, Bracket, Category, Club, Match, MatchStatus, Tournament
from app.services.brackets import DISQUALIFIED_STATUSES
from app.schemas import CategoryPodiumRead, PodiumAthleteRead

Medals = tuple[int | None, int | None, int | None]  # oro, plata, bronce (ids de atleta)
NO_MEDALS: Medals = (None, None, None)


def _loser(match: Match) -> int | None:
    return next((a for a in (match.athlete_red_id, match.athlete_blue_id) if a != match.winner_id), None)


def _bracket_medals(bracket: Bracket) -> Medals:
    final = max(bracket.matches, key=lambda m: m.round_number)
    if final.status not in (MatchStatus.FINISHED, MatchStatus.WALKOVER):
        return NO_MEDALS  # sin terminar, o `no_contest`: sin campeón
    gold = final.winner_id
    silver = _loser(final) if final.status == MatchStatus.FINISHED else None
    if bracket.size < 4:
        return gold, silver, None
    semifinals = [m for m in bracket.matches if m.next_match_id == final.id]
    own = next(m for m in semifinals if m.winner_id == gold)
    other = next(m for m in semifinals if m.winner_id != gold)
    # Sin rival real en su semifinal (bye o walkover), el bronce es el que perdió peleando la otra.
    semifinal = own if own.status == MatchStatus.FINISHED else other
    bronze = _loser(semifinal) if semifinal.status == MatchStatus.FINISHED else None
    return gold, silver, bronze


def _fought_a_match(bracket: Bracket, athlete_id: int) -> bool:
    return any(
        m.status == MatchStatus.FINISHED and athlete_id in (m.athlete_red_id, m.athlete_blue_id)
        for m in bracket.matches
    )


def _category_medals(category: Category) -> tuple[Medals, bool]:
    """Medallas de la categoría y si el oro es campeón sin pelea."""
    bracket = category.bracket
    if bracket is None:
        cleared = [r for r in category.registrations if r.weigh_in_status not in DISQUALIFIED_STATUSES]
        only_one = len(category.registrations) == 1 and len(cleared) == 1
        return ((cleared[0].athlete_id, None, None) if only_one else NO_MEDALS), only_one
    medals = _bracket_medals(bracket)
    gold = medals[0]
    return medals, gold is not None and not _fought_a_match(bracket, gold)


def list_podiums(db: Session, tournament: Tournament) -> list[CategoryPodiumRead]:
    """Podio de cada categoría que no es Festival, en el orden en que se listan las categorías (por id)."""
    categories = [
        c
        for c in db.scalars(
            select(Category)
            .where(Category.tournament_id == tournament.id)
            .options(
                selectinload(Category.bracket).selectinload(Bracket.matches),
                selectinload(Category.registrations),
                joinedload(Category.age_division),
                joinedload(Category.grade_group),
            )
            .order_by(Category.id)
        )
        if not c.is_festival
    ]
    results = [(c, *_category_medals(c)) for c in categories]
    athlete_ids = {a for _, medals, _ in results for a in medals if a is not None}
    athletes = {
        row.id: PodiumAthleteRead(id=row.id, name=row.name, club_id=row.club_id, club_name=row.club_name)
        for row in db.execute(
            select(Athlete.id, Athlete.name, Athlete.club_id, Club.name.label("club_name"))
            .join(Club, Athlete.club_id == Club.id)
            .where(Athlete.id.in_(athlete_ids))
        )
    }
    return [
        CategoryPodiumRead(
            category_id=c.id,
            category_name=c.name,
            gold=athletes.get(gold),
            silver=athletes.get(silver),
            bronze=athletes.get(bronze),
            without_fight=without_fight,
        )
        for c, (gold, silver, bronze), without_fight in results
    ]
