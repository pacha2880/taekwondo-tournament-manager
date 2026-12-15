"""Las dos modalidades al azar por semilla (las mismas SIM_SEEDS / SIM_SEED del simulador de torneos)."""

import pytest

from tests.simulation.modality_actions import ModalitySimulation
from tests.simulation.test_simulation import seeds_to_run


@pytest.mark.parametrize("seed", seeds_to_run())
def test_simulated_athletes_register_once_per_modality(seed, client):
    try:
        ModalitySimulation(seed, client).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation/test_modality_simulation.py -q") from exc
