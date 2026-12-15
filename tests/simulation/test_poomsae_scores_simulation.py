"""Puntajes de poomsae al azar por semilla (las mismas SIM_SEEDS / SIM_SEED del simulador de torneos)."""

from datetime import date

import pytest

from app.models import Athlete, Category, Registration, WeighInStatus
from tests.simulation.poomsae_scores import PoomsaeScoreSimulation
from tests.simulation.test_simulation import seeds_to_run
from tests.test_api_poomsae_scores import make_poomsae_category


@pytest.mark.parametrize("seed", seeds_to_run())
def test_simulated_poomsae_scores_keep_the_ranking_ordered_without_ties(
    seed, client, club, category, db_session, set_tournament_status, clock
):
    set_tournament_status(client, category["tournament_id"], "in_progress")
    combat = db_session.get(Category, category["id"])
    categories = {}
    for number in range(3):
        poomsae = make_poomsae_category(db_session, combat)
        poomsae.age_label = f"Poomsae {number}"
        ids = []
        for i in range(2 + number * 2):
            athlete = Athlete(
                name=f"P{number} {i:02d}", ci=str(8_000_000 + number * 10 + i), birth_date=date(2012, 1, 1),
                gender=poomsae.gender, grade="kup_6", weight_kg=40, club_id=club["id"],
            )
            db_session.add(athlete)
            db_session.flush()
            registration = Registration(athlete_id=athlete.id, category_id=poomsae.id, weigh_in_status=WeighInStatus.NOT_REQUIRED)
            db_session.add(registration)
            db_session.flush()
            ids.append(registration.id)
        categories[poomsae.id] = ids
    db_session.commit()
    try:
        PoomsaeScoreSimulation(seed, client, lambda minutes: clock.advance(minutes=minutes), categories, category["tournament_id"]).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation/test_poomsae_scores_simulation.py -q") from exc
