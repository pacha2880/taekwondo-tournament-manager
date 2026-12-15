"""Resultados de un torneo: el podio de cada categoría, a partir de sus llaves, y el ranking de clubes."""

from collections import Counter, defaultdict
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Athlete, Bracket, Category, Club, Match, MatchStatus, Tournament
from app.services.brackets import DISQUALIFIED_STATUSES
from app.schemas import CategoryPodiumRead, ClubRankingRead, ExhibitionCandidateRead, PodiumAthleteRead

Medals = tuple[int | None, int | None, int | None]  # oro, plata, bronce (ids de atleta)
NO_MEDALS: Medals = (None, None, None)


def _fought_loser(match: Match) -> int | None:
    """Quien perdió peleando `match`; nadie si no se peleó (pase directo, walkover, sin combate)."""
    if match.status != MatchStatus.FINISHED:
        return None
    return next(a for a in (match.athlete_red_id, match.athlete_blue_id) if a != match.winner_id)


def _bracket_medals(bracket: Bracket) -> Medals:
    """El retiro en la final conserva la plata; en una semifinal no da bronce. Quien queda descalificado nunca llega."""
    final = max(bracket.matches, key=lambda m: m.round_number)
    if final.status not in (MatchStatus.FINISHED, MatchStatus.WALKOVER):
        return NO_MEDALS  # sin terminar, o `no_contest`: sin campeón
    gold = final.winner_id
    silver = final.forfeited_athlete_id or _fought_loser(final)
    if bracket.size < 4:
        return gold, silver, None
    semifinals = [m for m in bracket.matches if m.next_match_id == final.id]
    own = next(m for m in semifinals if m.winner_id == gold)
    other = next(m for m in semifinals if m.winner_id != gold)
    # Si no llegó rival a la final, la plata es quien perdió con el campeón en su semifinal (peleando o por retiro).
    silver = silver or _fought_loser(own) or own.forfeited_athlete_id
    # Si nadie perdió peleando una semifinal, el bronce es de quien se retiró en una (pasó el pesaje: no es descalificado).
    candidates = (_fought_loser(own), _fought_loser(other), own.forfeited_athlete_id, other.forfeited_athlete_id)
    bronze = next((a for a in candidates if a not in (None, silver)), None)
    return gold, silver, bronze


def _had_a_real_rival(bracket: Bracket, athlete_id: int) -> bool:
    """Peleó un combate o ganó uno porque su rival se retiró; los byes y los walkovers automáticos no cuentan."""
    return any(
        athlete_id in (m.athlete_red_id, m.athlete_blue_id)
        and (m.status == MatchStatus.FINISHED or m.forfeited_athlete_id is not None)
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
    return medals, gold is not None and not _had_a_real_rival(bracket, gold)


class CategoryMedals(NamedTuple):
    category: Category
    medals: Medals
    without_fight: bool


def load_categories(db: Session, tournament: Tournament) -> list[Category]:
    return list(
        db.scalars(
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
    )


def category_medals(categories: list[Category]) -> list[CategoryMedals]:
    """Medallas (ids de atleta) de cada categoría de combate que no es Festival, en el orden recibido. Las que aún no se
    definen son `None`. Poomsae no entra: sus medallas salen del puntaje (0.14.0, carril de poomsae)."""
    return [CategoryMedals(c, *_category_medals(c)) for c in categories if not c.is_festival and not c.is_poomsae]


def _podium_athletes(db: Session, athlete_ids: set[int]) -> dict[int, PodiumAthleteRead]:
    return {
        row.id: PodiumAthleteRead(id=row.id, name=row.name, club_id=row.club_id, club_name=row.club_name)
        for row in db.execute(
            select(Athlete.id, Athlete.name, Athlete.club_id, Club.name.label("club_name"))
            .join(Club, Athlete.club_id == Club.id)
            .where(Athlete.id.in_(athlete_ids))
        )
    }


def list_podiums(db: Session, tournament: Tournament) -> list[CategoryPodiumRead]:
    """Podio de cada categoría de combate que no es Festival, en el orden en que se listan las categorías (por id)."""
    results = category_medals(load_categories(db, tournament))
    athletes = _podium_athletes(db, {a for r in results for a in r.medals if a is not None})
    return [
        CategoryPodiumRead(
            category_id=r.category.id,
            category_name=r.category.name,
            gold=athletes.get(r.medals[0]),
            silver=athletes.get(r.medals[1]),
            bronze=athletes.get(r.medals[2]),
            without_fight=r.without_fight,
        )
        for r in results
    ]


def exhibition_candidates(db: Session, tournament: Tournament) -> list[ExhibitionCandidateRead]:
    """Los campeones sin pelea del torneo (uno por categoría; un atleta campeón en dos categorías aparece dos veces),
    con en cuántas llaves de exhibición del torneo está cada uno. Festival nunca."""
    champions = [(r.category, r.medals[0]) for r in category_medals(load_categories(db, tournament)) if r.without_fight]
    in_brackets = Counter(
        athlete_id
        for bracket in tournament.exhibition_brackets
        for match in bracket.matches
        if match.round_number == 1
        for athlete_id in (match.athlete_red_id, match.athlete_blue_id)
        if athlete_id is not None
    )
    athletes = _podium_athletes(db, {athlete_id for _, athlete_id in champions})
    return [
        ExhibitionCandidateRead(
            **athletes[athlete_id].model_dump(),
            category_id=category.id,
            category_name=category.name,
            exhibition_brackets=in_brackets[athlete_id],
        )
        for category, athlete_id in champions
    ]


def club_ranking(db: Session, tournament: Tournament) -> list[ClubRankingRead]:
    """Ranking de clubes con los puntos del torneo, calculado al pedirlo. Solo clubes con algún punto, medalla o niño de Festival."""
    categories = load_categories(db, tournament)
    festival_athletes = [r.athlete_id for c in categories if c.is_festival for r in c.registrations]
    # Sin llave, el único inscrito suma «sin pelea»; el campeón de una llave siempre suma oro.
    medals = [
        (kind, athlete_id)
        for r in category_medals(categories)
        for kind, athlete_id in zip(("gold" if r.category.bracket else "without_fight", "silver", "bronze"), r.medals)
        if athlete_id is not None
    ]
    club_of = dict(
        db.execute(
            select(Athlete.id, Athlete.club_id).where(
                Athlete.id.in_({a for _, a in medals} | set(festival_athletes))
            )
        ).all()
    )
    tally: defaultdict[int, Counter] = defaultdict(Counter)
    for kind, athlete_id in medals:
        tally[club_of[athlete_id]][kind] += 1
    for athlete_id in festival_athletes:
        tally[club_of[athlete_id]]["festival"] += 1

    names = dict(db.execute(select(Club.id, Club.name).where(Club.id.in_(list(tally)))).all())
    ranking = [
        ClubRankingRead(
            club_id=club_id,
            club_name=names[club_id],
            points=count["gold"] * tournament.points_gold
            + count["silver"] * tournament.points_silver
            + count["bronze"] * tournament.points_bronze
            + count["without_fight"] * tournament.points_without_fight
            + count["festival"] * tournament.points_festival,
            gold=count["gold"],
            silver=count["silver"],
            bronze=count["bronze"],
            without_fight=count["without_fight"],
            festival=count["festival"],
        )
        for club_id, count in tally.items()
    ]
    ranking = [c for c in ranking if c.points or c.gold or c.silver or c.bronze or c.without_fight or c.festival]
    return sorted(ranking, key=lambda c: (-c.points, -c.gold, -c.silver, -c.bronze, c.club_name))
