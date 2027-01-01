from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import utc_now_naive
from app.models import Category, Match, MatchStatus, Registration, Tournament
from app.schemas.results import AwardPlaceRead, ScoresheetRead
from app.services.access import get_or_404, lock_and_reread_or_404, require_results_known
from app.services.live_board import load_matches, scheduled_match_reads
from app.services.poomsae import poomsae_places
from app.services.results import category_medals, load_categories, podium_athletes
from app.services.weigh_in import DISQUALIFIED_STATUSES

Place = tuple[int, int] | None
LOST_MATCH_STATUSES = (MatchStatus.FINISHED, MatchStatus.WALKOVER)
_OTHER_SEMIFINALIST_ONCE_THE_PODIUM_HAS_THE_BRONZE = (4, 4)


def _eliminated_place(category: Category, athlete_id: int, final_decided: bool) -> Place:
    bracket = category.bracket
    lost = next(
        (
            m
            for m in bracket.matches
            if m.status in LOST_MATCH_STATUSES
            and athlete_id in (m.athlete_red_id, m.athlete_blue_id)
            and m.winner_id not in (None, athlete_id)
        ),
        None,
    )
    if lost is None:
        return None
    rounds = bracket.size.bit_length() - 1
    lost_in_semifinal = lost.round_number == rounds - 1
    if lost_in_semifinal and final_decided:
        return _OTHER_SEMIFINALIST_ONCE_THE_PODIUM_HAS_THE_BRONZE
    rounds_after_the_lost_one = rounds - lost.round_number
    return 2**rounds_after_the_lost_one + 1, 2 ** (rounds_after_the_lost_one + 1)


def _places_by_registration(categories: list[Category]) -> dict[int, Place]:
    medals_of = {r.category.id: r.medals for r in category_medals(categories)}
    places: dict[int, Place] = {}
    for category in categories:
        medals = medals_of.get(category.id)
        only_one = len(category.registrations) == 1
        ranked_places = poomsae_places(category) if category.is_poomsae and not only_one else {}
        for registration in category.registrations:
            place: Place = None
            if medals is not None and registration.weigh_in_status not in DISQUALIFIED_STATUSES:
                if registration.athlete_id in medals:
                    place = (medals.index(registration.athlete_id) + 1,) * 2
                elif category.is_poomsae:
                    ranked_place = ranked_places.get(registration.id)
                    place = (ranked_place,) * 2 if ranked_place else None
                elif category.bracket is not None:
                    place = _eliminated_place(category, registration.athlete_id, final_decided=medals[0] is not None)
            places[registration.id] = place
    return places


def _award_rows(db: Session, tournament_id: int, categories: list[Category]) -> list[AwardPlaceRead]:
    places = _places_by_registration(categories)
    people = podium_athletes(db, tournament_id, {r.athlete_id for c in categories for r in c.registrations})
    rows = []
    for category in categories:
        category_rows = []
        for r in category.registrations:
            place_min, place_max = places[r.id] or (None, None)
            category_rows.append(
                AwardPlaceRead(
                    registration_id=r.id,
                    athlete_id=r.athlete_id,
                    athlete_name=people[r.athlete_id].name,
                    club_name=people[r.athlete_id].club_name,
                    category_id=category.id,
                    category_name=category.name,
                    place_min=place_min,
                    place_max=place_max,
                    award_delivered=r.award_delivered_at is not None,
                    award_delivered_at=r.award_delivered_at,
                    award_delivered_by=r.award_delivered_by,
                )
            )
        rows += sorted(category_rows, key=lambda row: (row.place_min is None, row.place_min, row.registration_id))
    return rows


def competitor_places(db: Session, tournament: Tournament) -> list[AwardPlaceRead]:
    return _award_rows(db, tournament.id, load_categories(db, tournament))


def set_award_delivered(db: Session, registration_id: int, delivered_by: str | None) -> AwardPlaceRead:
    registration, tournament = lock_and_reread_or_404(db, Registration, registration_id)
    require_results_known(tournament)
    if delivered_by is None:
        registration.award_delivered_at = registration.award_delivered_by = None
    elif registration.award_delivered_at is None:
        _require_a_place(registration)
        registration.award_delivered_at = utc_now_naive()
        registration.award_delivered_by = delivered_by
    return next(row for row in _award_rows(db, tournament.id, [registration.category]) if row.registration_id == registration.id)


def _require_a_place(registration: Registration) -> None:
    if registration.poomsae_absence:
        raise HTTPException(409, "Está marcado ausente en poomsae: no tiene lugar")
    category = registration.category
    if not category.is_festival and _places_by_registration([category])[registration.id] is None:
        if registration.poomsae_score:
            raise HTTPException(409, "No llegó al puntaje mínimo: no tiene lugar")
        raise HTTPException(409, "Todavía no tiene lugar: sigue compitiendo o quedó descalificado en el pesaje")


def category_scoresheet(db: Session, category_id: int) -> ScoresheetRead:
    category = get_or_404(db, Category, category_id)
    tournament = category.tournament
    require_results_known(tournament)
    if category.is_poomsae:
        raise HTTPException(422, "El acta es de combates: la de poomsae todavía no está disponible")
    matches = []
    if category.bracket is not None:
        query = select(Match).where(Match.bracket_id == category.bracket.id).order_by(Match.round_number, Match.slot)
        matches = scheduled_match_reads(db, tournament, load_matches(db, query))
    return ScoresheetRead(
        tournament_name=tournament.name,
        tournament_date=tournament.date,
        tournament_location=tournament.location,
        category_id=category.id,
        category_name=category.name,
        area_name=category.area.name if category.area else None,
        matches=matches,
        places=_award_rows(db, tournament.id, [category]),
    )
