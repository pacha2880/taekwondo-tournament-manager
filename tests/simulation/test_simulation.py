"""Simulador de torneos: genera torneos al azar, los corre por la API y verifica los invariantes.

Por defecto corre pocas semillas para que la suite siga rápida. Para más:
    SIM_SEEDS=500 .venv/bin/pytest tests/simulation -q      (semillas 1 a 500, más las de regresión)
    SIM_SEED=123 .venv/bin/pytest tests/simulation -q       (solo esa, para reproducir un fallo; admite 7,12,30)
Ver tests/simulation/README.md.
"""

import os
import random
from pathlib import Path

import pytest

from app.api import tournaments as tournaments_api
from tests.simulation.generator import generate_tournament
from tests.simulation.corrections import CorrectingSimulation as Simulation

DEFAULT_SEEDS = 1  # un torneo son ~300 requests, de 3 a 12 s según el tamaño que salga
KNOWN_BUGS: dict[int, str] = {}  # semilla -> bug de la app todavía sin arreglar (se corre como xfail)
REGRESSION_FILE = Path(__file__).with_name("regression_seeds.txt")


def seeds_to_run() -> list[int]:
    """SIM_SEED=7,12 corre solo esas (reproducir un fallo); si no, las de regresión más 1..SIM_SEEDS."""
    if "SIM_SEED" in os.environ:
        return [int(seed) for seed in os.environ["SIM_SEED"].split(",")]
    lines = (line.split("#")[0].strip() for line in REGRESSION_FILE.read_text().splitlines())
    regression = [int(line) for line in lines if line]
    count = int(os.environ.get("SIM_SEEDS", DEFAULT_SEEDS))
    return sorted(set(regression) | set(range(1, count + 1)))


@pytest.fixture()
def seeded_draw(monkeypatch):
    """El sorteo de `start` usa la semilla del torneo, para que un fallo se repita igual."""
    generate_bracket = tournaments_api.generate_bracket

    def _seed(seed: int) -> None:
        rng = random.Random(f"draw-{seed}")
        monkeypatch.setattr(tournaments_api, "generate_bracket", lambda db, category: generate_bracket(db, category, rng=rng))

    return _seed


@pytest.mark.parametrize(
    "seed",
    [pytest.param(seed, marks=pytest.mark.xfail(reason=KNOWN_BUGS[seed], strict=True)) if seed in KNOWN_BUGS else seed for seed in seeds_to_run()],
)
def test_simulated_tournament_keeps_every_invariant(seed, client, anon_client, clock, seeded_draw):
    spec = generate_tournament(seed)
    seeded_draw(seed)
    try:
        Simulation(spec, client, anon_client, clock).run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\n{spec.summary()}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation -q") from exc
