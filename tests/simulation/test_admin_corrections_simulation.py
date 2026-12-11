"""El admin corrige en el pesaje al azar por semilla (las mismas SIM_SEEDS / SIM_SEED del simulador de torneos)."""

import pytest

from tests.simulation.admin_corrections import AdminCorrectionSimulation
from tests.simulation.test_simulation import seeds_to_run


@pytest.mark.parametrize("seed", seeds_to_run())
def test_simulated_admin_corrections_keep_registrations_fitting_and_freeze_on_start(seed, client):
    try:
        AdminCorrectionSimulation(seed, client).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation/test_admin_corrections_simulation.py -q") from exc
