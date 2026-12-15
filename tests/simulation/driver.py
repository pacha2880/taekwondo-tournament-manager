"""Corre un `TournamentSpec` de punta a punta por la API y verifica los invariantes en cada etapa.

Recibe clientes HTTP (hoy `TestClient`; mañana httpx contra un servidor) y una función para mover la hora de la app.
Todo lo que decide al azar sale de `random.Random(spec.seed)`, así que la misma semilla repite el mismo torneo.
"""

import random
from collections import Counter
from datetime import timedelta

from tests.simulation import invariants as inv
from tests.simulation import phases
from tests.simulation.award_actions import AwardActions
from tests.simulation.generator import TOURNAMENT_DATE, AthleteSpec, TournamentSpec
from tests.simulation.queue_actions import QueueActions

FORFEIT_RATE = 0.06
UNDO_FORFEIT_RATE = 0.3
TIED_ROUND_RATE = 0.05
# Los chequeos que cuestan un request extra se hacen en una muestra: cada request son ~50 ms.
ELIGIBLE_CHECK_RATE = 0.3
FINISHED_RESEND_RATE = 0.1
PRIVATE_FIELDS = ("ci", "birth_date", "weight_kg", "first_weight_kg", "second_weight_kg")


class Api:
    """Llama a la API y falla si la respuesta no es la esperada. Ningún request puede dar 500 (L3)."""

    def __init__(self, client):
        self.client = client

    def call(self, method: str, path: str, expected: int = 200, **kwargs):
        resp = self.client.request(method, f"/api/v1{path}", **kwargs)
        assert resp.status_code < 500, f"L3: {method} {path} → {resp.status_code}"
        assert resp.status_code == expected, f"{method} {path} → {resp.status_code} (esperado {expected}): {resp.text[:300]}"
        if resp.status_code >= 400:
            assert isinstance(resp.json().get("detail"), str), f"L3: {method} {path} sin `detail` de texto"
        return resp.json() if resp.content else None

    def get(self, path: str, expected: int = 200, **kwargs):
        return self.call("GET", path, expected, **kwargs)

    def post(self, path: str, json=None, expected: int = 200):
        return self.call("POST", path, expected, json=json)


class Simulation:
    def __init__(self, spec: TournamentSpec, client, anon_client, clock):
        """`clock` es la hora de la app: `.now` (datetime con zona) y `.advance(**timedelta)`."""
        self.spec = spec
        self.api = Api(client)
        self.anon = Api(anon_client)
        self.clock = clock
        self.rng = random.Random(f"driver-{spec.seed}")
        self.tournament_id: int | None = None
        self.registrations: dict[int, dict] = {}  # por athlete_id, con la categoría esperada en "category"
        self.athletes: dict[int, AthleteSpec] = {}
        self.seen_phase: dict[int, int] = {}
        self.queue = QueueActions(self)
        self.awards = AwardActions(self)

    def run(self) -> None:
        self.create_tournament()
        self.queue.check_new_tournament()
        self.register_athletes()
        self.weigh_in()
        self.queue.prepare()
        self.awards.before_start()
        self.start()
        self.queue.after_start()
        self.play()
        self.queue.exhibition()
        self.awards.before_finish()
        self.finish()
        self.awards.after_finish()

    # --- Preparación e inscripción --------------------------------------------------------------------------------

    def create_tournament(self) -> None:
        clubs = [self.api.post("/clubs", {"name": name}, expected=201)["id"] for name in self.spec.clubs]
        self.club_ids = clubs
        tournament = self.api.post(
            "/tournaments",
            {"name": f"Simulación {self.spec.seed}", "date": TOURNAMENT_DATE.isoformat(), "location": "Simulador"},
            expected=201,
        )
        self.tournament_id = tournament["id"]
        url = f"/tournaments/{self.tournament_id}"
        self.api.post(f"{url}/start", expected=409)  # L1
        if not self.spec.structure.is_default:
            last_group_id = self.api.get(f"{url}/category-structure")["grade_groups"][-1]["id"]
            self.api.call("PUT", f"{url}/category-structure", json=self.spec.structure.put_payload(last_group_id))
        self.structure = self.api.get(f"{url}/category-structure")
        self.categories = self.api.get("/categories", params={"tournament_id": self.tournament_id})
        self.points = {
            "gold": tournament["points_gold"],
            "silver": tournament["points_silver"],
            "bronze": tournament["points_bronze"],
            "without_fight": tournament["points_without_fight"],
            "festival": tournament["points_festival"],
        }

    def register_athletes(self) -> None:
        url = f"/tournaments/{self.tournament_id}"
        assert self.api.get(url)["status"] == "draft", "L1: un torneo nuevo no nace en draft"
        self.api.post(f"{url}/open-registration", expected=409)  # L1: sin fecha límite
        deadline = self.clock.now + timedelta(days=30)
        self.api.call("PATCH", url, json={"registration_deadline": deadline.isoformat()})
        self.api.post(f"{url}/open-registration")
        for spec in self.spec.athletes:
            body = {
                "name": spec.name,
                "ci": spec.ci,
                "birth_date": spec.birth_date.isoformat(),
                "gender": spec.gender,
                "grade": spec.grade,
                "weight_kg": spec.weight_kg,
                "club_id": self.club_ids[spec.club],
            }
            athlete = self.api.post("/athletes", body, expected=201)
            category = inv.expected_category(athlete, self.structure, self.categories, TOURNAMENT_DATE.year)
            if self.rng.random() < ELIGIBLE_CHECK_RATE:  # la inscripción ya confirma que encaja; esto, que encaja en una sola
                eligible = self.api.get(f"/athletes/{athlete['id']}/eligible-categories", params={"tournament_id": self.tournament_id})
                assert [c["id"] for c in eligible if c["discipline"] == "sparring"] == [category["id"]], f"I1: {spec.name} encaja en {[c['name'] for c in eligible]}, debería ser {category['name']}"
            if self.rng.random() < 0.1:
                wrong = self.rng.choice([c for c in self.categories if c["id"] != category["id"]])
                self.api.post("/registrations", {"athlete_id": athlete["id"], "category_id": wrong["id"]}, expected=422)  # I2
            registration = self.api.post("/registrations", {"athlete_id": athlete["id"], "category_id": category["id"]}, expected=201)
            if self.rng.random() < 0.05:
                self.api.post("/registrations", {"athlete_id": athlete["id"], "category_id": category["id"]}, expected=409)  # I2
            registration["category"] = category
            self.registrations[athlete["id"]] = registration
            self.athletes[athlete["id"]] = spec

    # --- Pesaje ---------------------------------------------------------------------------------------------------

    def weigh_in(self) -> None:
        url = f"/tournaments/{self.tournament_id}"
        some = next(iter(self.registrations.values()))
        self.api.post(f"/registrations/{some['id']}/weigh-in", {"weight_kg": 40}, expected=409)  # L2: aún no es pesaje
        if self.rng.random() < 0.5:
            self.api.post(f"{url}/close-registration")
        else:
            self.clock.advance(days=31)  # L1: `weigh_in` llega solo al vencer la fecha límite
        assert self.api.get(url)["status"] == "weigh_in", "L1: el torneo no pasó a pesaje"

        for athlete_id, registration in self.rng.sample(list(self.registrations.items()), len(self.registrations)):
            spec = self.athletes[athlete_id]
            path = f"/registrations/{registration['id']}"
            if spec.weigh_in_plan == "festival":
                self.api.post(f"{path}/weigh-in", {"weight_kg": spec.weight_kg}, expected=409)
                continue
            status = "pending"
            for i, weight in enumerate(spec.weigh_in_weights):
                if i == 1:
                    status = self.api.post(f"{path}/second-weigh-in")["weigh_in_status"]
                    assert status == "second_allowed", f"W1: segundo pesaje habilitado da {status}"
                fits = inv.fits_weight(weight, registration["category"])
                status = self.api.post(f"{path}/weigh-in", {"weight_kg": weight})["weigh_in_status"]
                expected = "cleared" if fits else ("failed_first" if i == 0 else "disqualified")
                assert status == expected, f"W1/W2: {spec.name} pesó {weight} kg en {registration['category']['name']} y quedó {status}, debería {expected}"
            if spec.weigh_in_plan == "second_undecided" and status == "failed_first":
                status = self.api.post(f"{path}/second-weigh-in")["weigh_in_status"]
            if spec.weigh_in_plan == "fail_disqualified":
                status = self.api.post(f"{path}/disqualify")["weigh_in_status"]
                assert status == "disqualified", f"W1: descalificar da {status}"
            if status in ("cleared", "disqualified"):
                self.api.post(f"{path}/weigh-in", {"weight_kg": spec.weight_kg}, expected=409)  # W1: ya decidido
            registration["weigh_in_status"] = status

    # --- Inicio y llaves ------------------------------------------------------------------------------------------

    def start(self) -> None:
        url = f"/tournaments/{self.tournament_id}"
        self.api.get(f"{url}/podiums", expected=409)  # L2: resultados antes de empezar
        started = self.api.post(f"{url}/start")
        assert started["status"] == "in_progress"
        expected_no_show = {a for a, r in self.registrations.items() if r["weigh_in_status"] == "pending" and self.athletes[a].weigh_in_plan != "festival"}
        assert {row["athlete_id"] for row in started["not_weighed_in"]} == expected_no_show, "W3: `not_weighed_in` no es la lista de los que no se pesaron"
        keys = [(row["category_name"], row["name"], row["registration_id"]) for row in started["not_weighed_in"]]
        assert keys == sorted(keys), "W3: `not_weighed_in` no está ordenada por categoría y nombre"

        closed = self.api.get("/registrations", params={"tournament_id": self.tournament_id})
        for registration in closed:
            before = self.registrations[registration["athlete"]["id"]]["weigh_in_status"]
            after = registration["weigh_in_status"]
            expected = {"pending": "no_show", "failed_first": "disqualified", "second_allowed": "disqualified"}.get(before, before)
            if self.athletes[registration["athlete"]["id"]].weigh_in_plan == "festival":
                expected = "not_required"
            assert after == expected, f"W3: inscripción {registration['id']} pasó de {before} a {after}, debería {expected}"
            self.registrations[registration["athlete"]["id"]].update(weigh_in_status=after, athlete=registration["athlete"])
        self.disqualified = {a for a, r in self.registrations.items() if r["weigh_in_status"] in inv.DISQUALIFIED}

        by_category = Counter(r["category"]["id"] for r in self.registrations.values())
        self.brackets: dict[int, dict] = {}
        for category in self.categories:
            has_bracket = category["age_label"] != "Festival" and by_category[category["id"]] >= 2
            if not has_bracket:
                if by_category[category["id"]]:
                    self.api.get(f"/categories/{category['id']}/bracket", expected=404)  # B1
                continue
            bracket = self.api.get(f"/categories/{category['id']}/bracket")
            registrations = [r for r in self.registrations.values() if r["category"]["id"] == category["id"]]
            inv.check_bracket_structure(bracket, registrations)
            inv.check_bracket_progress(bracket, self.disqualified)
            self.brackets[category["id"]] = bracket
        self.check_privacy()

    def check_privacy(self) -> None:
        """L4: sin token, inscritos y llaves no muestran datos personales."""
        for category_id in list(self.brackets)[:3]:
            for path in (f"/categories/{category_id}/registrants", f"/categories/{category_id}/bracket"):
                text = str(self.anon.get(path))
                assert not any(f"'{field}'" in text for field in PRIVATE_FIELDS), f"L4: {path} muestra datos personales"

    # --- Combates -------------------------------------------------------------------------------------------------

    def refresh(self, category_id: int) -> dict:
        bracket = self.api.get(f"/categories/{category_id}/bracket")
        inv.check_bracket_progress(bracket, self.disqualified)
        inv.check_win_methods(bracket)
        phases.check_phases(bracket, self.seen_phase)
        self.brackets[category_id] = bracket
        return bracket

    def play(self) -> None:
        url = f"/tournaments/{self.tournament_id}"
        while True:
            open_categories = [c for c, b in self.brackets.items() if inv.ready_matches(b)]
            if not open_categories:
                break
            if self.rng.random() < 0.05:
                self.api.post(f"{url}/finish", expected=409)  # T1: quedan combates
            category_id = self.rng.choice(open_categories)
            match = self.rng.choice(inv.ready_matches(self.brackets[category_id]))
            phases.exercise(self.api, self.rng, match)
            if self.rng.random() < FORFEIT_RATE:
                self.forfeit(category_id, match)
            else:
                self.fight(match)
            self.refresh(category_id)
            self.queue.tick()
            self.awards.tick(category_id)
        for category_id, bracket in self.brackets.items():
            assert inv.is_finished(bracket), f"T1: la llave de la categoría {category_id} quedó con combates sin jugar"

    def fight(self, match: dict) -> None:
        path = f"/matches/{match['id']}/rounds"
        red_wins = self.rng.random() < 0.5
        order = [red_wins, red_wins] if self.rng.random() < 0.6 else self.rng.choice([[red_wins, not red_wins, red_wins], [not red_wins, red_wins, red_wins]])
        if self.rng.random() < TIED_ROUND_RATE:
            points = self.rng.randint(0, 15)
            self.api.post(path, {"round_number": 1, "red_points": points, "blue_points": points}, expected=422)  # P3
        for number, red in enumerate(order, start=1):
            loser = self.rng.randint(0, 15)
            winner = loser + self.rng.randint(1, 12)
            red_points, blue_points = (winner, loser) if red else (loser, winner)
            self.api.post(path, {"round_number": number, "red_points": red_points, "blue_points": blue_points}, expected=201)
        if self.rng.random() < FINISHED_RESEND_RATE:
            self.api.post(path, {"round_number": len(order) + 1, "red_points": 1, "blue_points": 0}, expected=409)  # terminado

    def after_undo(self, undone: dict) -> None:
        """Hook: un retiro deshecho vuelve a `pending`; el simulador base lo deja para que `play` lo pelee."""

    def forfeit_payload(self, athlete_id: int) -> dict:
        return {"athlete_id": athlete_id}

    def forfeit(self, category_id: int, match: dict) -> None:
        path = f"/matches/{match['id']}/forfeit"
        athlete_id = self.rng.choice([match["athlete_red_id"], match["athlete_blue_id"]])
        payload = self.forfeit_payload(athlete_id)
        result = self.api.post(path, payload)
        assert result["status"] == "walkover" and result["forfeited_athlete_id"] == athlete_id, "P5: el retiro no quedó registrado"
        assert result["win_method"] == payload.get("win_method", "withdrawal"), "K1: el retiro no guardó su motivo"
        if self.rng.random() >= UNDO_FORFEIT_RATE:
            return
        bracket = self.refresh(category_id)
        following = next((m for m in bracket["matches"] if m["id"] == match["next_match_id"]), None)
        can_undo = inv.is_undoable_forfeit(self.api.get(f"/matches/{match['id']}"), following)  # K4: una corrección pudo cambiarlo
        if can_undo and following and following["athlete_red_id"] and following["athlete_blue_id"] and following["phase"] == "pending":
            phases.exercise(self.api, self.rng, following)  # F13: el siguiente puede quedar llamado o inspeccionado
        undone = self.api.call("DELETE", path, expected=200 if can_undo else 409)
        if can_undo:
            assert undone["status"] == "pending" and undone["winner_id"] is None, "P5: deshacer el retiro no volvió el combate a pendiente"
            self.after_undo(undone)
            if following:
                after = self.api.get(f"/matches/{following['id']}")
                assert (after["phase"], after["red_inspected"], after["blue_inspected"]) == ("pending", False, False), "F13: deshacer el retiro dejó al combate siguiente con fase"

    # --- Fin, podio y ranking -------------------------------------------------------------------------------------

    def finish(self) -> None:
        url = f"/tournaments/{self.tournament_id}"
        self.api.post(f"{url}/finish")
        some_match = next((m for b in self.brackets.values() for m in b["matches"] if m["status"] == "finished"), None)
        if some_match:
            self.api.post(f"/matches/{some_match['id']}/rounds", {"round_number": 9, "red_points": 1, "blue_points": 0}, expected=409)  # L2
        self.api.post(f"{url}/start", expected=409)  # L1: no vuelve atrás

        podiums = {p["category_id"]: p for p in self.anon.get(f"{url}/podiums")}
        festival_ids = {c["id"] for c in self.categories if c["age_label"] == "Festival"}
        poomsae_ids = {c["id"] for c in self.categories if c["discipline"] == "poomsae"}  # sus medallas salen del puntaje
        assert set(podiums) == {c["id"] for c in self.categories} - festival_ids - poomsae_ids, "T3: el podio no trae una entrada por categoría de combate no Festival"
        for category_id, podium in podiums.items():
            registrations = [r for r in self.registrations.values() if r["category"]["id"] == category_id]
            medals, without_fight = inv.expected_medals(self.brackets.get(category_id), registrations)
            inv.check_medals(medals, self.disqualified)
            got = tuple(podium[kind]["id"] if podium[kind] else None for kind in ("gold", "silver", "bronze"))
            assert got == medals, f"T3: podio de {podium['category_name']} es {got}, debería ser {medals}"
            assert podium["without_fight"] == without_fight, f"T3: `without_fight` de {podium['category_name']} es {podium['without_fight']}"
            champion_possible = any(r["weigh_in_status"] not in inv.DISQUALIFIED for r in registrations)
            if category_id in self.brackets:
                assert (medals[0] is not None) == champion_possible, f"T2: {podium['category_name']} campeón {medals[0]} con habilitados={champion_possible}"

        festival_clubs = [r["athlete"]["club_id"] for r in self.registrations.values() if r["category"]["id"] in festival_ids]
        expected = inv.expected_ranking(list(podiums.values()), festival_clubs, set(self.brackets), self.points)
        ranking = self.anon.get(f"{url}/ranking")
        got = {row["club_id"]: {key: row[key] for key in ("points", *self.points)} for row in ranking}
        assert got == expected, f"Ranking {got}, debería ser {expected}"
        order = [(-row["points"], -row["gold"], -row["silver"], -row["bronze"], row["club_name"]) for row in ranking]
        assert order == sorted(order), "Ranking mal ordenado"
