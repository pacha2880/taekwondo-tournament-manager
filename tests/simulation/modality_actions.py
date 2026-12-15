"""Las dos modalidades al azar (0.14.0): atletas que se inscriben en combate y/o poomsae de un mismo torneo.

No importa `app`: el oráculo sale de las reglas del backlog (tablas de la 0.14.0). Invariantes:
M1 inscribir da 201 solo donde encaja (género, edad y grado; el peso solo en combate), 409 si ya está en esa categoría o
en otra de la misma modalidad, 422 si no encaja; M2 a lo sumo una inscripción por modalidad y atleta; M3 una inscripción
de poomsae nace `not_required`, no se pesa (409) y no pasa a `no_show` ni a `not_weighed_in` al iniciar; M4 una categoría
de poomsae no tiene llave y la cola de combates nunca tiene poomsae; M5 nunca un 5xx.
"""

import random

TOURNAMENT_YEAR = 2026
# Grupos de grado de la Copa Diamante (datos de la estructura inicial).
GRADE_GROUPS = {"Principiantes": range(0, 5), "Novatos": range(5, 9), "Avanzados": range(9, 15)}
GRADES = [f"kup_{n}" for n in range(10, 0, -1)] + ["dan"]  # de menor a mayor
ATHLETES = 14


class ModalitySimulation:
    def __init__(self, seed: int, client):
        self.rng = random.Random(f"modality-{seed}")
        self.client = client

    def call(self, method: str, path: str, **kwargs):
        resp = self.client.request(method, f"/api/v1{path}", **kwargs)
        assert resp.status_code < 500, f"M5: {method} {path} → {resp.status_code}: {resp.text[:200]}"
        return resp

    @staticmethod
    def fits(athlete: dict, category: dict) -> bool:
        age = TOURNAMENT_YEAR - int(athlete["birth_date"][:4])
        if athlete["gender"] != category["gender"] or age < category["min_age"]:
            return False
        if category["max_age"] is not None and age > category["max_age"]:
            return False
        if category["grade_group_name"] is not None:
            if GRADES.index(athlete["grade"]) not in GRADE_GROUPS[category["grade_group_name"]]:
                return False
        if category["discipline"] == "sparring":
            low, high = category["min_weight"], category["max_weight"]
            if (low is not None and athlete["weight_kg"] < low) or (high is not None and athlete["weight_kg"] > high):
                return False
        return True

    def run(self) -> None:
        rng = self.rng
        club = self.call("POST", "/clubs", json={"name": "Dojang Modalidades"}).json()
        tournament = self.call("POST", "/tournaments", json={"name": "Copa Modalidades", "date": f"{TOURNAMENT_YEAR}-11-15", "location": "San Salvador"}).json()
        url = f"/tournaments/{tournament['id']}"
        assert self.call("PATCH", url, json={"registration_deadline": "2026-06-01T00:00:00+00:00"}).status_code == 200
        assert self.call("POST", f"{url}/open-registration").status_code == 200
        categories = self.call("GET", f"/categories?tournament_id={tournament['id']}").json()
        by_id = {c["id"]: c for c in categories}
        assert len(categories) == 242, f"M1: {len(categories)} categorías"

        athletes = []
        for index in range(ATHLETES):
            athletes.append(self.call("POST", "/athletes", json={
                "name": f"Atleta {index:02d}", "ci": str(8000000 + index), "gender": rng.choice(["male", "female"]),
                "birth_date": f"{rng.randint(2004, 2016)}-0{rng.randint(1, 9)}-15", "grade": rng.choice(GRADES),
                "weight_kg": round(rng.uniform(25, 85), 1), "club_id": club["id"],
            }).json())

        held: dict[int, list[dict]] = {a["id"]: [] for a in athletes}
        for _ in range(ATHLETES * 8):
            athlete = rng.choice(athletes)
            fitting = [c for c in categories if self.fits(athlete, c)]
            category = rng.choice(fitting if fitting and rng.random() < 0.8 else categories)
            resp = self.call("POST", "/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
            mine = held[athlete["id"]]
            if not self.fits(athlete, category):
                expected = 422
            elif any(c["id"] == category["id"] for c in mine):
                expected = 409
            elif any(c["discipline"] == category["discipline"] for c in mine):
                expected = 409
            else:
                expected = 201
            assert resp.status_code == expected, f"M1: {athlete['name']} en {category['name']} → {resp.status_code}, esperado {expected}: {resp.text[:150]}"
            if expected == 201:
                mine.append(category)
                if category["discipline"] == "poomsae" or category["age_label"] == "Festival":
                    assert resp.json()["weigh_in_status"] == "not_required", f"M3: {category['name']} nace {resp.json()['weigh_in_status']}"

        self.check_one_per_modality(tournament)
        assert self.call("POST", f"{url}/close-registration").status_code == 200
        registrations = self.call("GET", f"/registrations?tournament_id={tournament['id']}").json()
        weighed_sparring = set()
        for registration in registrations:
            category = by_id[registration["category"]["id"]]
            weigh = self.call("POST", f"/registrations/{registration['id']}/weigh-in", json={"weight_kg": registration["athlete"]["weight_kg"]})
            if category["discipline"] == "poomsae":
                assert weigh.status_code == 409, f"M3: se pesó una inscripción de poomsae ({weigh.status_code})"
            elif weigh.status_code == 200:
                weighed_sparring.add(registration["id"])
        started = self.call("POST", f"{url}/start")
        assert started.status_code == 200, f"M5: start → {started.status_code}: {started.text[:200]}"
        for row in started.json()["not_weighed_in"]:
            assert by_id[row["category_id"]]["discipline"] == "sparring", f"M3: poomsae en not_weighed_in: {row}"
        for registration in self.call("GET", f"/registrations?tournament_id={tournament['id']}").json():
            if by_id[registration["category"]["id"]]["discipline"] == "poomsae":
                assert registration["weigh_in_status"] == "not_required", f"M3: poomsae quedó {registration['weigh_in_status']}"
        self.check_one_per_modality(tournament)
        for category in self.call("GET", f"/categories?tournament_id={tournament['id']}&discipline=poomsae").json():
            assert not category["has_bracket"], f"M4: {category['name']} tiene llave"
        for area in self.call("GET", f"{url}/areas").json():
            for match in self.call("GET", f"/areas/{area['id']}/queue").json():
                assert match["category_id"] is None or by_id[match["category_id"]]["discipline"] == "sparring", f"M4: poomsae en la cola: {match}"

    def check_one_per_modality(self, tournament: dict) -> None:
        seen = set()
        for registration in self.call("GET", f"/registrations?tournament_id={tournament['id']}").json():
            key = (registration["athlete"]["id"], registration["category"]["discipline"])
            assert key not in seen, f"M2: {key} tiene dos inscripciones de la misma modalidad"
            seen.add(key)
