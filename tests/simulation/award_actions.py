"""Acciones de la mesa de premiación (0.12.0) que el simulador juega entre los combates: leer la premiación, marcar y
desmarcar entregas, pedir el acta. Usa su propio `rng` para no cambiar lo que sortea cada semilla. Los invariantes
(`award_invariants.py`) son los códigos `A1`..`A6` del README."""

import random
from datetime import datetime

from tests.simulation import award_invariants as inv

CHECK_RATE = 0.15


class AwardActions:
    def __init__(self, simulation):
        self.sim = simulation
        self.api = simulation.api
        self.rng = random.Random(f"awards-{simulation.spec.seed}")
        self.delivered: dict[int, tuple[str, str]] = {}  # inscripción → (hora, quién) que quedó al marcarla

    @property
    def url(self) -> str:
        return f"/tournaments/{self.sim.tournament_id}"

    def before_start(self) -> None:
        """A6: sin torneo iniciado no hay premiación ni acta."""
        self.api.get(f"{self.url}/awards", expected=409)
        self.api.get(f"/categories/{self.sim.categories[0]['id']}/scoresheet", expected=409)
        self.api.call("PUT", f"/registrations/{next(iter(self.sim.registrations.values()))['id']}/award", expected=409)

    # --- Lecturas con su oráculo -------------------------------------------------------------------------------------

    def podiums(self) -> dict[int, dict]:
        return {p["category_id"]: p for p in self.api.get(f"{self.url}/podiums")}

    def category_expected(self, category: dict, podiums: dict[int, dict]) -> dict:
        registrations = [r for r in self.sim.registrations.values() if r["category"]["id"] == category["id"]]
        podium = None if category["age_label"] == "Festival" else podiums[category["id"]]
        return inv.expected_places(self.sim.brackets.get(category["id"]), registrations, podium)

    def check_category(self, category_id: int, rows: list[dict] | None = None) -> list[dict]:
        rows = rows if rows is not None else self.api.get(f"{self.url}/awards")
        category = next(c for c in self.sim.categories if c["id"] == category_id)
        mine = [r for r in rows if r["category_id"] == category_id]
        inv.check_category_rows(mine, self.category_expected(category, self.podiums()), category["name"])
        self.check_deliveries(mine)
        return mine

    def check_deliveries(self, rows: list[dict]) -> None:
        for row in rows:
            marked = self.delivered.get(row["registration_id"])
            assert row["award_delivered"] == (marked is not None), f"A4: la entrega de la inscripción {row['registration_id']} no es la marcada"
            assert (row["award_delivered_at"], row["award_delivered_by"]) == (marked or (None, None)), "A4: hora o quién de la entrega cambiaron"

    # --- Entre combates -------------------------------------------------------------------------------------------

    def tick(self, category_id: int) -> None:
        """Después de un combate de la categoría, a veces la mesa de premiación lee y marca."""
        if self.rng.random() >= CHECK_RATE:
            return
        rows = self.api.get(f"{self.url}/awards")
        inv.check_rows_shape(rows, [c["id"] for c in self.sim.categories])
        mine = self.check_category(category_id, rows)
        self.mark_or_unmark(self.rng.choice(mine))

    def mark_or_unmark(self, row: dict) -> None:
        path = f"/registrations/{row['registration_id']}/award"
        festival = next(c for c in self.sim.categories if c["id"] == row["category_id"])["age_label"] == "Festival"
        if row["place_min"] is None and not festival:
            self.api.call("PUT", path, expected=409)  # A4: sigue compitiendo o descalificado en el pesaje
            assert row["registration_id"] not in self.delivered
            return
        if self.rng.random() < 0.25 and row["registration_id"] in self.delivered:
            unmarked = self.api.call("DELETE", path)
            assert not unmarked["award_delivered"] and unmarked["award_delivered_at"] is None, "A4: desmarcar no limpió la entrega"
            del self.delivered[row["registration_id"]]
            return
        marked = self.api.call("PUT", path)
        assert marked["award_delivered"], "A4: marcar no dejó la entrega"
        self.delivered.setdefault(row["registration_id"], (marked["award_delivered_at"], marked["award_delivered_by"]))
        at = datetime.fromisoformat(marked["award_delivered_at"].replace("Z", "+00:00"))
        assert at <= self.sim.clock.now, "A4: la hora de la entrega es del futuro"
        assert self.api.call("PUT", path) == marked, "A4: marcar dos veces cambió algo"

    # --- Al terminar los combates y el torneo ------------------------------------------------------------------------

    def check_everything(self) -> None:
        """Todas las categorías, el acta de cada una y la premiación sin las llaves de exhibición."""
        rows = self.api.get(f"{self.url}/awards")
        inv.check_rows_shape(rows, [c["id"] for c in self.sim.categories])
        registered = {r["id"] for r in self.sim.registrations.values()}
        assert {r["registration_id"] for r in rows} == registered and len(rows) == len(registered), "A1: la premiación no tiene una fila por inscripción"
        for category in self.sim.categories:
            mine = self.check_category(category["id"], rows)
            if mine:
                sheet = self.api.get(f"/categories/{category['id']}/scoresheet")
                inv.check_scoresheet(sheet, self.sim.brackets.get(category["id"]), mine, category)
        for row in rows:
            if self.rng.random() < 0.5:
                self.mark_or_unmark(row)

    def before_finish(self) -> None:
        self.check_everything()

    def after_finish(self) -> None:
        self.check_everything()
