"""Usuarios del equipo al azar por semilla (las mismas SIM_SEEDS / SIM_SEED del simulador de torneos)."""

import pytest

from tests.simulation.team_actions import TeamSimulation
from tests.simulation.test_simulation import seeds_to_run


@pytest.mark.parametrize("seed", seeds_to_run())
def test_simulated_team_keeps_every_invariant(seed, client, anon_client):
    try:
        TeamSimulation(seed, client, anon_client).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation/test_team_simulation.py -q") from exc
