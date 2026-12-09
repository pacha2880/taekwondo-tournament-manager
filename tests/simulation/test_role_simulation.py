"""Permisos por rol al azar por semilla (las mismas SIM_SEEDS / SIM_SEED del simulador de torneos)."""

import pytest

from tests.simulation.role_actions import RoleSimulation
from tests.simulation.test_simulation import seeds_to_run


@pytest.mark.parametrize("seed", seeds_to_run())
def test_simulated_roles_are_allowed_and_denied_as_the_table_says(seed, client, anon_client):
    try:
        RoleSimulation(seed, client, anon_client).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation/test_role_simulation.py -q") from exc
