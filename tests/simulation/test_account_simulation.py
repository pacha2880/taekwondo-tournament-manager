"""Cuentas al azar por semilla (las mismas SIM_SEEDS / SIM_SEED del simulador de torneos)."""

import pytest

from tests.simulation.account_actions import AccountSimulation
from tests.simulation.test_simulation import seeds_to_run


@pytest.mark.parametrize("seed", seeds_to_run())
def test_simulated_accounts_never_see_each_others_data_and_only_register_where_they_fit(seed, client, anon_client, firebase):
    try:
        AccountSimulation(seed, client, anon_client, firebase).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation/test_account_simulation.py -q") from exc
