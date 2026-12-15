"""Simulador de torneos: genera torneos al azar, los corre por la API y verifica los invariantes.

Por defecto corre pocas semillas para que la suite siga rápida. Para más:
    SIM_SEEDS=500 .venv/bin/pytest tests/simulation -q      (semillas 1 a 500)
    SIM_SEED=123 .venv/bin/pytest tests/simulation -q       (solo esa, para reproducir un fallo)
"""

import os
import random

import pytest

from app.api import tournaments as tournaments_api
from tests.simulation.driver import Simulation
from tests.simulation.generator import generate_tournament

DEFAULT_SEEDS = 3  # cada torneo son ~300 requests, ~10 s
SEEDS = [int(os.environ["SIM_SEED"])] if "SIM_SEED" in os.environ else range(1, int(os.environ.get("SIM_SEEDS", DEFAULT_SEEDS)) + 1)


@pytest.fixture()
def seeded_draw(monkeypatch):
    """El sorteo de `start` usa la semilla del torneo, para que un fallo se repita igual."""
    generate_bracket = tournaments_api.generate_bracket

    def _seed(seed: int) -> None:
        rng = random.Random(f"draw-{seed}")
        monkeypatch.setattr(tournaments_api, "generate_bracket", lambda db, category: generate_bracket(db, category, rng=rng))

    return _seed


@pytest.mark.parametrize("seed", SEEDS)
def test_simulated_tournament_keeps_every_invariant(seed, client, anon_client, clock, seeded_draw):
    spec = generate_tournament(seed)
    seeded_draw(seed)
    try:
        Simulation(spec, client, anon_client, clock).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\n{spec.summary()}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation -q") from exc
