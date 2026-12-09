"""Premiación y acta (tablas «Premiación» y «Datos para el acta» de la 0.12.0 en docs/BACKLOG.md).

Los lugares 1, 2 y 3 salen de `category_medals` (`app/services/results.py`), así que siempre coinciden con el podio; el
resto, de la ronda donde cada uno quedó eliminado. El podio y el ranking no cambian. Las llaves de exhibición no
entran. Cada función hace flush, no commit: lo hace quien llama.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import Athlete, Category, Club, Match, MatchStatus, Registration, Tournament
from app.schemas import AwardPlaceRead, ScoresheetRead
from app.services.brackets import DISQUALIFIED_STATUSES
from app.services.live_board import load_matches, scheduled_match_reads
from app.services.results import load_categories, category_medals

Place = tuple[int, int] | None
LOST_MATCH_STATUSES = (MatchStatus.FINISHED, MatchStatus.WALKOVER)


def _eliminated_place(category: Category, athlete_id: int, final_decided: bool) -> Place:
    """El lugar de quien perdió un combate de la llave (los lugares 1 a 3 ya salieron del podio); nulo si sigue."""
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
    if lost.round_number == rounds - 1 and final_decided:
        return 4, 4  # el bronce ya es 3 por el podio; el otro semifinalista es 4
    behind = rounds - lost.round_number
    return 2**behind + 1, 2 ** (behind + 1)


def _places_by_registration(categories: list[Category]) -> dict[int, Place]:
    medals_of = {r.category.id: r.medals for r in category_medals(categories)}
    places: dict[int, Place] = {}
    for category in categories:
        medals = medals_of.get(category.id)  # Festival no tiene podio ni lugares
        for registration in category.registrations:
            place: Place = None
            if medals is not None and registration.weigh_in_status not in DISQUALIFIED_STATUSES:
                if registration.athlete_id in medals:
                    place = (medals.index(registration.athlete_id) + 1,) * 2
                elif category.bracket is not None:
                    place = _eliminated_place(category, registration.athlete_id, final_decided=medals[0] is not None)
            places[registration.id] = place
    return places


def _award_rows(db: Session, categories: list[Category]) -> list[AwardPlaceRead]:
    places = _places_by_registration(categories)
    registrations = [r for c in categories for r in c.registrations]
    people = {
        row.id: row
        for row in db.execute(
            select(Athlete.id, Athlete.name, Club.name.label("club_name"))
            .join(Club, Athlete.club_id == Club.id)
            .where(Athlete.id.in_({r.athlete_id for r in registrations}))
        )
    }
    rows = []
    for category in categories:
        category_rows = [
            AwardPlaceRead(
                registration_id=r.id,
                athlete_id=r.athlete_id,
                athlete_name=people[r.athlete_id].name,
                club_name=people[r.athlete_id].club_name,
                category_id=category.id,
                category_name=category.name,
                place_min=(places[r.id] or (None, None))[0],
                place_max=(places[r.id] or (None, None))[1],
                award_delivered=r.award_delivered_at is not None,
                award_delivered_at=r.award_delivered_at,
                award_delivered_by=r.award_delivered_by,
            )
            for r in category.registrations
        ]
        rows += sorted(category_rows, key=lambda row: (row.place_min is None, row.place_min, row.registration_id))
    return rows


def competitor_places(db: Session, tournament: Tournament) -> list[AwardPlaceRead]:
    """Una fila por inscripción, por categoría (orden de `GET /categories`) y lugar.

    En una llave de R rondas en total (`bracket_rounds`), quien pierde en la ronda r antes de semifinales queda
    `2^(R-r)+1`–`2^(R-r+1)`; quien perdió una semifinal, 3–4 hasta que se define la final; quien sigue compitiendo, los
    descalificados del pesaje y Festival, lugar nulo.
    """
    return _award_rows(db, load_categories(db, tournament))


def category_places(db: Session, category: Category) -> list[AwardPlaceRead]:
    """Lo mismo que `competitor_places`, solo de una categoría."""
    return _award_rows(db, [category])


def set_award_delivered(db: Session, registration: Registration, delivered: bool, by: str) -> None:
    """Marca (o desmarca) que el competidor recibió lo suyo, con la hora del servidor y quién. 409 si todavía no tiene
    lugar (sigue compitiendo o quedó descalificado en el pesaje), salvo en Festival. Marcar dos veces no cambia nada."""
    if not delivered:
        registration.award_delivered_at = registration.award_delivered_by = None
    elif registration.award_delivered_at is None:
        category = registration.category
        if not category.is_festival and _places_by_registration([category])[registration.id] is None:
            raise HTTPException(
                status_code=409,
                detail="Todavía no tiene lugar: sigue compitiendo o quedó descalificado en el pesaje",
            )
        registration.award_delivered_at = clock.utc_now().replace(tzinfo=None)
        registration.award_delivered_by = by
    db.flush()


def category_scoresheet(db: Session, category: Category) -> ScoresheetRead:
    """Datos del acta de la categoría: torneo, área, combates con rounds, ganador y motivo, y los lugares. Sin CI,
    fecha de nacimiento ni peso."""
    tournament = category.tournament
    matches = []
    if category.bracket is not None:
        matches = scheduled_match_reads(
            db,
            tournament,
            load_matches(
                db,
                select(Match).where(Match.bracket_id == category.bracket.id).order_by(Match.round_number, Match.slot),
            ),
        )
    return ScoresheetRead(
        tournament_name=tournament.name,
        tournament_date=tournament.date,
        tournament_location=tournament.location,
        category_id=category.id,
        category_name=category.name,
        area_name=category.area.name if category.area else None,
        matches=matches,
        places=category_places(db, category),
    )
