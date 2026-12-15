"""Puntajes de poomsae al azar (0.14.0): carga, empates, correcciones dentro y fuera de plazo, clasificación y `finish`.

No importa `app`: el oráculo es la tabla «Puntaje», «Corregir un puntaje» y «Clasificación» de la 0.14.0 del backlog.
Invariantes (códigos `P1`..`P5` del README):
P1 cargar da `200` solo sin puntaje y sin empate (`409` si ya tiene, `422` si otro de la categoría tiene ese puntaje);
P2 corregir da `200` dentro del plazo, `409` pasado el plazo o sin puntaje, `422` si empata con otro; P3 la
clasificación va ordenada por puntaje descendente, sin empates ni lugares repetidos, con los sin puntaje al final y sin
datos privados; P4 la bitácora reconstruye el valor anterior de cada corrección; P5 `finish` solo con todos los
puntajes y después nada cambia (`409`). Nunca un 5xx (`N4`).
"""

import random

SCORE_POOL = [round(5 + step * 0.25, 4) for step in range(21)]  # pocos valores: los empates salen solos
PRIVATE_FIELDS = {"ci", "birth_date", "weight_kg", "first_weight_kg", "second_weight_kg"}
WINDOW_MINUTES = 30
STEPS = 70


class PoomsaeScoreSimulation:
    def __init__(self, seed: int, client, advance_clock, categories: dict[int, list[int]], tournament_id: int):
        """`categories`: id de cada categoría de poomsae → ids de sus inscripciones. `advance_clock(minutes)` mueve la hora."""
        self.rng = random.Random(f"poomsae-scores-{seed}")
        self.client = client
        self.advance_clock = advance_clock
        self.categories = categories
        self.tournament_id = tournament_id
        self.category_of = {r: c for c, regs in categories.items() for r in regs}
        self.scores: dict[int, float] = {}
        self.recorded_at: dict[int, int] = {}
        self.history: dict[int, list[float]] = {r: [] for r in self.category_of}
        self.now = 0
        self.finished = False

    def call(self, method: str, path: str, expected: int, **kwargs):
        resp = self.client.request(method, f"/api/v1{path}", **kwargs)
        what = f"{method} {path} → {resp.status_code}"
        assert resp.status_code < 500, f"N4: {what}: {resp.text[:200]}"
        assert resp.status_code == expected, f"{what} (esperado {expected}): {resp.text[:300]}"
        if resp.status_code >= 400:
            assert isinstance(resp.json().get("detail"), str), f"N4: {what} sin `detail` de texto"
        return resp.json() if resp.content else None

    def tied(self, registration: int, score: float) -> bool:
        category = self.category_of[registration]
        return any(
            round(other, 4) == round(score, 4)
            for r, other in self.scores.items()
            if r != registration and self.category_of[r] == category
        )

    def random_score(self) -> float:
        return self.rng.choice(SCORE_POOL)

    def record(self) -> None:
        registration = self.rng.choice(list(self.category_of))
        score = self.random_score()
        if self.finished or registration in self.scores:
            expected = 409
        elif self.tied(registration, score):
            expected = 422
        else:
            expected = 200
        body = self.call("PUT", f"/registrations/{registration}/poomsae-score", expected, json={"score": score})
        if expected == 200:
            assert body["score"] == score and [c["previous_score"] for c in body["corrections"]] == self.history[registration], f"P1: {body}"
            self.scores[registration] = score
            self.recorded_at[registration] = self.now

    def correct(self) -> None:
        registration = self.rng.choice(list(self.category_of))
        score = None if self.rng.random() < 0.15 else self.random_score()
        in_time = registration in self.scores and self.now - self.recorded_at[registration] <= WINDOW_MINUTES
        if self.finished or not in_time:
            expected = 409
        elif score is not None and self.tied(registration, score):
            expected = 422
        else:
            expected = 204 if score is None else 200
        self.call("POST", f"/registrations/{registration}/poomsae-score/corrections", expected, json={"score": score})
        if expected in (200, 204):
            self.history[registration].append(self.scores[registration])
            if score is None:
                del self.scores[registration]
                del self.recorded_at[registration]
            else:
                self.scores[registration] = score

    def read_ranking(self) -> None:
        for category, registrations in self.categories.items():
            rows = self.call("GET", f"/categories/{category}/poomsae-ranking", 200)
            assert sorted(r["registration_id"] for r in rows) == sorted(registrations), f"P3: {category} cambió de inscritos"
            for row in rows:
                assert not PRIVATE_FIELDS & set(row), f"P3: datos privados en {row}"
                assert row["score"] == self.scores.get(row["registration_id"]), f"P3: puntaje de {row}"
            scored = [r for r in rows if r["score"] is not None]
            assert rows[: len(scored)] == scored, f"P3: sin puntaje antes de uno con puntaje en {category}"
            assert [r["score"] for r in scored] == sorted((r["score"] for r in scored), reverse=True), "P3: sin ordenar"
            assert len({r["score"] for r in scored}) == len(scored), f"P3: empate en {category}"
            assert [r["place"] for r in scored] == list(range(1, len(scored) + 1)), "P3: lugares"
            assert all(r["place"] is None for r in rows[len(scored) :]), "P3: lugar sin puntaje"

    def read_logs(self) -> None:
        for registration, previous in self.history.items():
            entries = self.call("GET", f"/registrations/{registration}/poomsae-score/corrections", 200)
            assert [e["previous_score"] for e in entries] == previous, f"P4: bitácora de {registration}"

    def finish(self) -> None:
        missing = [r for r in self.category_of if r not in self.scores]
        self.call("POST", f"/tournaments/{self.tournament_id}/finish", 409 if missing or self.finished else 200)
        self.finished = self.finished or not missing

    def run(self) -> None:
        for _ in range(STEPS):
            action = self.rng.choices(
                ["record", "correct", "wait", "read", "finish"], weights=[40, 25, 15, 15, 5]
            )[0]
            if action == "wait":
                minutes = self.rng.choice([1, 5, 10, 20, 31])
                self.advance_clock(minutes)
                self.now += minutes
            elif action == "finish":
                self.finish()
            else:
                getattr(self, {"record": "record", "correct": "correct", "read": "read_ranking"}[action])()
        self.read_ranking()
        self.read_logs()
        self.finish()
        if not self.finished:  # P5: con los puntajes que faltan, `finish` pasa
            free = iter(s for s in SCORE_POOL)
            for registration in [r for r in self.category_of if r not in self.scores]:
                score = next(s for s in free if not self.tied(registration, s))
                self.call("PUT", f"/registrations/{registration}/poomsae-score", 200, json={"score": score})
                self.scores[registration] = score
                self.recorded_at[registration] = self.now
            self.finish()
            assert self.finished, "P5: finish no pasó con todos los puntajes"
        self.record()
        self.correct()
