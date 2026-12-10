"""El admin corrige hasta iniciar (0.13.0): con el torneo cerrado y en pesaje, el admin edita atletas, inscribe tarde,
retira, cambia de categoría y pesa al azar; después inicia y todo queda congelado.

No importa `app`: el oráculo es `tests/simulation/invariants.py` y la tabla «El admin corrige hasta iniciar» del
backlog. Invariantes (códigos `X1`..`X5` del README):
X1 inscribir en pesaje da `201` solo donde encaja el atleta (`422` en otra, `409` si ya está inscrito) y nace `pending`
(`not_required` en Festival); X2 todas las inscripciones encajan siempre con su atleta según el oráculo, también tras
editar o retirar; X3 editar a un atleta que deja de encajar es `409` sin cambiar nada, y con `confirm_withdrawal` su
inscripción pasa sola a la única categoría donde encaja, con el pesaje reiniciado (o se retira si no encaja en ninguna); X4 cambiar de categoría a una donde no encaja es `422`, y a la misma no toca el pesaje; X5 tras iniciar, inscribir,
retirar y cambiar de categoría dan `409` y no cambia nada. Nunca un 5xx (`N4`).
"""

import random

from tests.simulation import invariants as inv
from tests.simulation.account_actions import FIRST_NAMES, LAST_NAMES

TOURNAMENT_DATE = "2026-11-15"
TOURNAMENT_YEAR = 2026
STEPS = 50


class AdminCorrectionSimulation:
    def __init__(self, seed: int, client):
        self.rng = random.Random(f"admin-corrections-{seed}")
        self.client = client
        self.athletes: dict[int, dict] = {}
        self.registrations: dict[int, dict] = {}  # id → athlete_id, category_id, weigh_in_status
        self.counter = 0

    def call(self, method: str, path: str, expected: int, **kwargs):
        resp = self.client.request(method, f"/api/v1{path}", **kwargs)
        what = f"{method} {path} → {resp.status_code}"
        assert resp.status_code < 500, f"N4: {what}: {resp.text[:200]}"
        assert resp.status_code == expected, f"{what} (esperado {expected}): {resp.text[:300]}"
        if resp.status_code >= 400:
            assert isinstance(resp.json().get("detail"), str), f"N4: {what} sin `detail` de texto"
        return resp.json() if resp.content else None

    def new_athlete_body(self) -> dict:
        self.counter += 1
        return {
            "name": f"{self.rng.choice(FIRST_NAMES)} {self.rng.choice(LAST_NAMES)} {self.counter:03d}",
            "ci": str(9_000_000 + self.counter),
            "birth_date": f"{self.rng.randint(2000, 2021)}-{self.rng.randint(1, 12):02d}-{self.rng.randint(1, 28):02d}",
            "gender": self.rng.choice(["male", "female"]),
            "grade": self.rng.choice(inv.GRADES),
            "weight_kg": round(self.rng.uniform(18, 95), 1),
            "club_id": self.club_id,
        }

    def expected_category(self, athlete: dict) -> dict:
        return inv.expected_category(athlete, self.structure, self.categories, TOURNAMENT_YEAR)

    def registration_of(self, athlete_id: int) -> int | None:
        return next((rid for rid, r in self.registrations.items() if r["athlete_id"] == athlete_id), None)

    def setup(self) -> None:
        self.club_id = self.call("POST", "/clubs", 201, json={"name": "Dojang Admin"})["id"]
        tournament = self.call("POST", "/tournaments", 201, json={"name": "Copa Admin", "date": TOURNAMENT_DATE, "location": "San Salvador"})
        self.tournament_id = tournament["id"]
        url = f"/tournaments/{self.tournament_id}"
        self.call("PATCH", url, 200, json={"registration_deadline": "2026-06-01T00:00:00+00:00"})
        self.call("POST", f"{url}/open-registration", 200)
        self.structure = self.call("GET", f"{url}/category-structure", 200)
        self.categories = self.call("GET", f"/categories?tournament_id={self.tournament_id}", 200)
        for _ in range(8):
            body = self.new_athlete_body()
            created = self.call("POST", "/athletes", 201, json=body)
            self.athletes[created["id"]] = {**body, "id": created["id"]}
        for athlete in list(self.athletes.values())[:5]:
            self.enroll_right(athlete)
        self.call("POST", f"{url}/close-registration", 200)

    def enroll_right(self, athlete: dict) -> None:
        category = self.expected_category(athlete)
        created = self.call("POST", "/registrations", 201, json={"athlete_id": athlete["id"], "category_id": category["id"]})
        expected = "not_required" if category["is_festival"] else "pending"
        assert created["weigh_in_status"] == expected, f"X1: inscribir dejó {created['weigh_in_status']}, esperado {expected}"
        self.registrations[created["id"]] = {"athlete_id": athlete["id"], "category_id": category["id"], "weigh_in_status": expected}

    # --- Acciones del admin en el pesaje

    def register_late(self) -> None:
        athlete = self.rng.choice(list(self.athletes.values()))
        right = self.expected_category(athlete)
        category = right if self.rng.random() < 0.6 else self.rng.choice(self.categories)
        payload = {"athlete_id": athlete["id"], "category_id": category["id"]}
        if category["id"] != right["id"]:
            self.call("POST", "/registrations", 422, json=payload)  # X1
        elif self.registration_of(athlete["id"]) is not None:
            self.call("POST", "/registrations", 409, json=payload)  # X1
        else:
            self.enroll_right(athlete)

    def withdraw(self) -> None:
        if not self.registrations:
            return
        registration_id = self.rng.choice(sorted(self.registrations))
        self.call("DELETE", f"/registrations/{registration_id}", 204)
        del self.registrations[registration_id]
        self.call("DELETE", f"/registrations/{registration_id}", 404)

    def edit_athlete(self) -> None:
        athlete = self.rng.choice(list(self.athletes.values()))
        change = self.rng.choice([
            {"name": f"{self.rng.choice(FIRST_NAMES)} {self.rng.choice(LAST_NAMES)} {athlete['id']:03d}"},
            {"weight_kg": round(self.rng.uniform(18, 95), 1)},
            {"grade": self.rng.choice(inv.GRADES)},
            {"gender": self.rng.choice(["male", "female"])},
            {"birth_date": f"{self.rng.randint(2000, 2021)}-{self.rng.randint(1, 12):02d}-{self.rng.randint(1, 28):02d}"},
        ])
        url = f"/athletes/{athlete['id']}"
        proposed = {**athlete, **change}
        registration_id = self.registration_of(athlete["id"])
        if registration_id is not None and self.expected_category(proposed)["id"] != self.registrations[registration_id]["category_id"]:
            self.call("PATCH", url, 409, json=change)  # X3: sin confirmar no cambia nada
            assert self.call("GET", url, 200)["weight_kg"] == athlete["weight_kg"], "X3: el 409 cambió el atleta"
            if self.rng.random() < 0.5:
                return
            saved = self.call("PATCH", url, 200, json=change, params={"confirm_withdrawal": True})
            # X3: la inscripción pasa sola a la única categoría donde ahora encaja, con el pesaje reiniciado
            new = self.expected_category(proposed)
            assert saved["moved_registrations"] == [{"registration_id": registration_id, "category_id": new["id"]}], f"X3: {saved['moved_registrations']} ≠ pasar a {new['name']}"
            assert saved["withdrawn_category_ids"] == [], "X3: se retiró a quien encajaba en otra categoría"
            self.registrations[registration_id].update(category_id=new["id"], weigh_in_status="not_required" if new["is_festival"] else "pending")
        else:
            self.call("PATCH", url, 200, json=change)
        self.athletes[athlete["id"]] = proposed

    def change_category(self) -> None:
        if not self.registrations:
            return
        registration_id = self.rng.choice(sorted(self.registrations))
        registration = self.registrations[registration_id]
        category = self.rng.choice(self.categories)
        path = f"/registrations/{registration_id}"
        if category["id"] == registration["category_id"]:
            kept = self.call("PATCH", path, 200, json={"category_id": category["id"]})
            assert kept["weigh_in_status"] == registration["weigh_in_status"], f"X4: la misma categoría cambió el pesaje a {kept['weigh_in_status']}"
        else:  # X2: el atleta ya está en la única categoría donde encaja
            self.call("PATCH", path, 422, json={"category_id": category["id"]})

    def weigh(self) -> None:
        pending = [rid for rid, r in self.registrations.items() if r["weigh_in_status"] == "pending"]
        if not pending:
            return
        registration_id = self.rng.choice(pending)
        weight = self.athletes[self.registrations[registration_id]["athlete_id"]]["weight_kg"]
        done = self.call("POST", f"/registrations/{registration_id}/weigh-in", 200, json={"weight_kg": weight})
        self.registrations[registration_id]["weigh_in_status"] = done["weigh_in_status"]

    # --- Invariantes

    def check_registrations(self) -> None:
        listed = self.call("GET", f"/registrations?tournament_id={self.tournament_id}", 200)
        assert sorted(r["id"] for r in listed) == sorted(self.registrations), f"X2: inscripciones {[r['id'] for r in listed]} ≠ modelo {sorted(self.registrations)}"
        for registration in listed:
            mine = self.registrations[registration["id"]]
            athlete = self.athletes[mine["athlete_id"]]
            assert registration["category"]["id"] == self.expected_category(athlete)["id"], f"X2: {athlete['name']} inscrito en {registration['category']['name']}, no encaja"
            assert registration["weigh_in_status"] == mine["weigh_in_status"], f"X1: pesaje de {registration['id']}: {registration['weigh_in_status']} ≠ {mine['weigh_in_status']}"

    def check_frozen(self) -> None:
        """X5: iniciado el torneo, nada de inscribir, retirar ni cambiar de categoría."""
        for athlete in self.athletes.values():
            category = self.expected_category(athlete)
            self.call("POST", "/registrations", 409, json={"athlete_id": athlete["id"], "category_id": category["id"]})
        for registration_id, registration in self.registrations.items():
            self.call("DELETE", f"/registrations/{registration_id}", 409)
            self.call("PATCH", f"/registrations/{registration_id}", 409, json={"category_id": registration["category_id"]})
        self.check_registrations()

    def run(self) -> None:
        self.setup()
        self.check_registrations()
        actions = [(self.register_late, 4), (self.withdraw, 2), (self.edit_athlete, 5), (self.change_category, 2), (self.weigh, 3)]
        for _ in range(STEPS):
            self.rng.choices([a for a, _ in actions], weights=[w for _, w in actions])[0]()
            self.check_registrations()
        for registration_id, registration in list(self.registrations.items()):
            if registration["weigh_in_status"] == "pending":
                weight = self.athletes[registration["athlete_id"]]["weight_kg"]
                self.call("POST", f"/registrations/{registration_id}/weigh-in", 200, json={"weight_kg": weight})
                registration["weigh_in_status"] = "cleared"
        self.call("POST", f"/tournaments/{self.tournament_id}/start", 200)
        self.check_frozen()
