"""Acciones del administrador sobre áreas y cola (0.11.0) que el simulador juega entre los combates.

Usa su propio `rng`: así no cambia lo que ya sortean el generador y el driver para cada semilla. Los invariantes
(`queue_invariants.py`) son los códigos `Q1`..`Q5` del README.
"""

import random

from tests.simulation import invariants as inv
from tests.simulation import queue_invariants as qinv

ACTION_RATE = 0.25
COLORS = ["#FB8C00", "#8E24AA", "#00ACC1", "#6D4C41"]


class QueueActions:
    def __init__(self, simulation):
        self.sim = simulation
        self.api = simulation.api
        self.rng = random.Random(f"queue-{simulation.spec.seed}")
        self.assigned: dict[int, int | None] = {}  # categoría → área que el admin le dio antes de iniciar

    @property
    def url(self) -> str:
        return f"/tournaments/{self.sim.tournament_id}"

    def areas(self) -> list[dict]:
        areas = self.api.get(f"{self.url}/areas")
        assert [a["id"] for a in areas] == sorted(a["id"] for a in areas), "Q5: las áreas no vienen por id"
        return areas

    def queues(self) -> dict[int, list[dict]]:
        return {area["id"]: self.api.get(f"/areas/{area['id']}/queue") for area in self.areas()}

    def category_areas(self) -> dict[int, int | None]:
        categories = self.api.get("/categories", params={"tournament_id": self.sim.tournament_id})
        return {c["id"]: c["area_id"] for c in categories}

    # --- Antes de iniciar ------------------------------------------------------------------------------------------

    def check_new_tournament(self) -> None:
        areas = self.areas()
        assert [(a["name"], a["color"]) for a in areas] == [("Área 1", "#1E88E5"), ("Área 2", "#43A047")], "Q5: un torneo nuevo no nace con sus 2 áreas"
        assert all(area_id is None for area_id in self.category_areas().values()), "Q5: una categoría nueva nace con área"

    def prepare(self) -> None:
        """Crea áreas, asigna categorías (por selector) y a veces borra un área, todo antes de iniciar."""
        for _ in range(self.rng.choice([0, 0, 1, 2])):
            number = len(self.areas()) + 1
            self.api.post(f"{self.url}/areas", {"name": f"Área {number}", "color": self.rng.choice(COLORS)}, expected=201)
        areas = self.areas()
        self.api.post(f"{self.url}/areas", {"name": areas[0]["name"], "color": "#000000"}, expected=409)
        self.api.call("PUT", f"{self.url}/category-areas", expected=422, json={"area_id": areas[0]["id"]})  # sin selector
        for _ in range(self.rng.choice([0, 1, 2, 3])):
            self.assign_by_selector()
        if len(areas) > 1 and self.rng.random() < 0.3:
            gone = self.rng.choice(areas)
            self.api.call("DELETE", f"/areas/{gone['id']}", expected=204)
            self.assigned = {c: (None if a == gone["id"] else a) for c, a in self.assigned.items()}
        assert {c: a for c, a in self.category_areas().items() if c in self.assigned} == self.assigned, "Q5: las áreas asignadas no quedaron"

    def assign_by_selector(self) -> None:
        areas = self.areas()
        area_id = None if self.rng.random() < 0.2 else self.rng.choice(areas)["id"]
        categories = self.sim.categories
        kind = self.rng.choice(["division", "gender", "ids"])
        if kind == "division":
            division = self.rng.choice(self.sim.structure["age_divisions"])
            selector = {"age_division_id": division["id"]}
            chosen = [c for c in categories if c["age_label"] == division["name"]]
        elif kind == "gender":
            gender = self.rng.choice(["male", "female"])
            selector = {"gender": gender}
            chosen = [c for c in categories if c["gender"] == gender]
        else:
            chosen = self.rng.sample(categories, self.rng.randint(1, min(5, len(categories))))
            selector = {"category_ids": [c["id"] for c in chosen]}
        changed = self.api.call("PUT", f"{self.url}/category-areas", json={"area_id": area_id, **selector})
        assert {c["id"] for c in changed} <= {c["id"] for c in chosen}, "Q5: el selector cambió categorías que no eran"
        for category in chosen:
            self.assigned[category["id"]] = area_id

    # --- Al iniciar ------------------------------------------------------------------------------------------------

    def after_start(self) -> None:
        queues = self.queues()
        qinv.check_queues(queues)
        matches = [m for bracket in self.sim.brackets.values() for m in bracket["matches"]]
        qinv.check_every_pending_is_queued(matches, queues)
        order = {c["id"]: i for i, c in enumerate(self.sim.categories)}
        for area_id, queue in queues.items():
            qinv.check_phase_order(area_id, queue, order)
        category_areas = self.category_areas()
        qinv.check_categories_whole(queues, category_areas)
        for category_id, area_id in self.assigned.items():
            if area_id is not None:
                assert category_areas[category_id] == area_id, f"Q4: la categoría {category_id} perdió el área que le dio el admin"
        queued_categories = {m["category_id"] for queue in queues.values() for m in queue}
        assert all(category_areas[c] is not None for c in queued_categories), "Q4: una categoría con cola quedó sin área"
        counts = {c: sum(m["status"] == "pending" for m in b["matches"]) for c, b in self.sim.brackets.items()}
        counts = {c: n for c, n in counts.items() if n}
        expected = qinv.expected_distribution(counts, order, self.assigned, sorted(queues))
        got = {c: category_areas[c] for c in expected}
        assert got == expected, f"Q4: el reparto de las categorías sin área es {got}, debería ser {expected}"

    # --- Entre combates ---------------------------------------------------------------------------------------------

    def tick(self) -> None:
        """Después de cada combate jugado, a veces una acción del admin sobre la cola."""
        if self.rng.random() >= ACTION_RATE:
            return
        action = self.rng.choice([self.move, self.reorder, self.assign, self.delete_area, self.create_area, self.in_combat])
        action()
        self.check_consistent()

    def check_consistent(self) -> None:
        queues = self.queues()
        qinv.check_queues(queues)
        queued = {m["id"] for queue in queues.values() for m in queue}
        stale_pending = [m for b in self.sim.brackets.values() for m in b["matches"] if m["status"] == "pending" and m["id"] not in queued]
        for match in stale_pending:  # puede haber terminado desde que se leyó la llave, y haber salido con su área
            current = self.api.get(f"/matches/{match['id']}")
            assert current["status"] != "pending", f"Q1: el combate pendiente {match['id']} no está en ninguna cola"

    def pending_in(self, queues):
        return [(area_id, m) for area_id, queue in queues.items() for m in queue if qinv.is_pending(m)]

    def move(self) -> None:
        queues = self.queues()
        pending = self.pending_in(queues)
        if not pending:
            return
        _, match = self.rng.choice(pending)
        destination = self.rng.choice(list(queues))
        self.api.post(f"/matches/{match['id']}/move", {"area_id": destination})
        after = self.queues()
        assert {a: qinv.ids(q) for a, q in after.items()} == qinv.expected_move(queues, match["id"], destination), f"Q5: mover {match['id']} a {destination}"

    def reorder(self) -> None:
        queues = self.queues()
        candidates = [a for a, q in queues.items() if sum(qinv.is_pending(m) for m in q) >= 2]
        if not candidates:
            return
        area_id = self.rng.choice(candidates)
        pending = [m["id"] for m in queues[area_id] if qinv.is_pending(m)]
        if self.rng.random() < 0.2:
            self.api.call("PUT", f"/areas/{area_id}/queue", expected=422, json={"match_ids": pending[1:]})  # falta uno
            assert qinv.ids(self.api.get(f"/areas/{area_id}/queue")) == qinv.ids(queues[area_id]), "Q5: un 422 cambió la cola"
            return
        new_order = self.rng.sample(pending, len(pending))
        result = self.api.call("PUT", f"/areas/{area_id}/queue", json={"match_ids": new_order})
        assert qinv.ids(result) == qinv.expected_reorder(queues[area_id], new_order), f"Q5: reordenar el área {area_id}"
        assert qinv.ids(self.api.get(f"/areas/{area_id}/queue")) == qinv.ids(result), "Q5: la respuesta de reordenar no es la cola"

    def assign(self) -> None:
        queues = self.queues()
        categories = list(self.sim.brackets)
        if not categories:
            return
        category_id = self.rng.choice(categories)
        target = self.rng.choice(list(queues))
        category_area = self.category_areas()[category_id]
        expected = qinv.expected_assign(queues, category_id, category_area, target)
        changed = self.api.call("PUT", f"{self.url}/category-areas", json={"area_id": target, "category_ids": [category_id]})
        assert [c["id"] for c in changed] == ([] if category_area == target else [category_id]), "Q5: categorías que cambiaron"
        assert {a: qinv.ids(q) for a, q in self.queues().items()} == expected, f"Q5: asignar la categoría {category_id} al área {target}"

    def delete_area(self) -> None:
        queues = self.queues()
        if len(queues) < 2:
            self.api.call("DELETE", f"/areas/{next(iter(queues))}", expected=409)  # la única
            return
        area_id = self.rng.choice(list(queues))
        expected = qinv.expected_delete(queues, area_id)
        self.api.call("DELETE", f"/areas/{area_id}", expected=204)
        self.api.get(f"/areas/{area_id}/queue", expected=404)
        assert {a: qinv.ids(q) for a, q in self.queues().items()} == expected, f"Q5: borrar el área {area_id}"
        for match in queues[area_id]:
            if not qinv.is_pending(match):
                gone = self.api.get(f"/matches/{match['id']}")
                assert gone["area_id"] is None and gone["queue_position"] is None, "Q5: un terminado quedó con área"

    def create_area(self) -> None:
        number = max([int(a["name"].split()[-1]) for a in self.areas() if a["name"].split()[-1].isdigit()], default=0) + 1
        area = self.api.post(f"{self.url}/areas", {"name": f"Área {number}", "color": self.rng.choice(COLORS)}, expected=201)
        assert self.api.get(f"/areas/{area['id']}/queue") == [], "Q5: un área nueva no empieza vacía"

    def in_combat(self) -> None:
        """Deja un combate con un round cargado: no se borra su área ni se mueve ni entra a un reordenamiento; después
        lo termina para que el driver siga."""
        queues = self.queues()
        ready = [(a, m) for a, q in queues.items() for m in q if qinv.is_pending(m) and m["athlete_red_id"] and m["athlete_blue_id"]]
        if not ready:
            return
        area_id, match = self.rng.choice(ready)
        self.api.post(f"/matches/{match['id']}/rounds", {"round_number": 1, "red_points": 9, "blue_points": 1}, expected=201)
        before = {a: qinv.ids(q) for a, q in self.queues().items()}
        self.api.call("DELETE", f"/areas/{area_id}", expected=409)
        self.api.post(f"/matches/{match['id']}/move", {"area_id": area_id}, expected=409)
        pending = [m["id"] for m in self.api.get(f"/areas/{area_id}/queue") if qinv.is_pending(m)]
        self.api.call("PUT", f"/areas/{area_id}/queue", expected=422, json={"match_ids": pending + [match["id"]]})
        assert {a: qinv.ids(q) for a, q in self.queues().items()} == before, "Q5: un rechazo cambió la cola"
        self.api.post(f"/matches/{match['id']}/rounds", {"round_number": 2, "red_points": 9, "blue_points": 1}, expected=201)
        self.sim.refresh(match["category_id"])

    # --- Exhibición -------------------------------------------------------------------------------------------------

    def exhibition(self) -> None:
        """Al terminar los combates: a veces una llave de exhibición, que va a la cola y se juega o se borra."""
        candidates = self.api.get(f"{self.url}/exhibition-candidates")
        athlete_ids = sorted({c["id"] for c in candidates})
        if len(athlete_ids) < 2 or self.rng.random() < 0.3:
            return
        chosen = self.rng.sample(athlete_ids, self.rng.randint(2, min(4, len(athlete_ids))))
        area_id = self.rng.choice([None, *[a["id"] for a in self.areas()]])
        body = {"athlete_ids": chosen} if area_id is None else {"athlete_ids": chosen, "area_id": area_id}
        before = self.queues()
        loads = {a: sum(qinv.is_pending(m) for m in q) for a, q in before.items()}
        expected_area = area_id if area_id is not None else min(loads, key=lambda a: (loads[a], a))
        bracket = self.api.post(f"{self.url}/exhibition-brackets", body, expected=201)
        mine = sorted((m for m in bracket["matches"] if m["status"] == "pending"), key=lambda m: (m["round_number"], m["slot"]))
        after = self.queues()
        qinv.check_queues(after)
        assert qinv.ids(after[expected_area])[len(before[expected_area]):] == [m["id"] for m in mine], "Q5: la exhibición no quedó al final de su área"
        assert not [m for m in bracket["matches"] if m["status"] == "bye" and m["id"] in {i for q in after.values() for i in qinv.ids(q)}], "Q1: un pase directo de exhibición en la cola"
        if self.rng.random() < 0.4:
            self.api.call("DELETE", f"/exhibition-brackets/{bracket['id']}", expected=204)
            qinv.check_queues(self.queues())
            return
        while True:
            current = self.api.get(f"/exhibition-brackets/{bracket['id']}")
            ready = inv.ready_matches(current)
            if not ready:
                break
            self.sim.fight(self.rng.choice(ready))
        qinv.check_queues(self.queues())
