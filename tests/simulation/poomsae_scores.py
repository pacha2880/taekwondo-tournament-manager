import random

SCORE_POOL = [round(5 + step * 0.25, 4) for step in range(21)]
PRIVATE_FIELDS = {"ci", "birth_date", "weight_kg", "first_weight_kg", "second_weight_kg"}
WINDOW_MINUTES = 30
STEPS = 70


class PoomsaeScoreSimulation:
    def __init__(self, seed: int, client, advance_clock, categories: dict[int, list[int]], tournament_id: int):
        self.rng = random.Random(f"poomsae-scores-{seed}")
        self.client = client
        self.advance_clock = advance_clock
        self.categories = categories
        self.tournament_id = tournament_id
        self.category_of = {r: c for c, regs in categories.items() for r in regs}
        self.scores: dict[int, float] = {}
        self.absent: dict[int, str] = {}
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
        resent = registration in self.scores and round(self.scores[registration], 4) == round(score, 4)
        if self.finished or (registration in self.scores and not resent) or registration in self.absent:
            expected = 409
        elif resent:
            expected = 200
        elif self.tied(registration, score):
            expected = 422
        else:
            expected = 200
        body = self.call("PUT", f"/registrations/{registration}/poomsae-score", expected, json={"score": score})
        if expected == 200 and resent:
            assert body["score"] == score and [c["previous_score"] for c in body["corrections"]] == self.history[registration], f"P1: {body}"
        elif expected == 200:
            assert body["score"] == score and [c["previous_score"] for c in body["corrections"]] == self.history[registration], f"P1: {body}"
            self.scores[registration] = score
            self.recorded_at[registration] = self.now

    def mark_absent(self) -> None:
        registration = self.rng.choice(list(self.category_of))
        reason = self.rng.choice(["no_show", "withdrawn"])
        expected = 409 if self.finished or registration in self.scores else 200
        body = self.call("PUT", f"/registrations/{registration}/poomsae-absence", expected, json={"reason": reason})
        if expected == 200:
            assert body == {"registration_id": registration, "reason": reason}, f"A1: {body}"
            self.absent[registration] = reason

    def unmark_absent(self) -> None:
        registration = self.rng.choice(list(self.category_of))
        expected = 204 if registration in self.absent and not self.finished else 409
        self.call("DELETE", f"/registrations/{registration}/poomsae-absence", expected)
        if expected == 204:
            del self.absent[registration]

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
            assert all(r["absence"] == self.absent.get(r["registration_id"]) for r in rows), f"A2: motivo de ausente en {category}"
            absent_rows = [r for r in rows if r["absence"]]
            assert rows[len(rows) - len(absent_rows) :] == absent_rows, f"A2: ausentes no van al final en {category}"
            assert not any(r["score"] is not None for r in absent_rows), f"A3: ausente con puntaje en {category}"
            assert [r["score"] for r in scored] == sorted((r["score"] for r in scored), reverse=True), "P3: sin ordenar"
            assert len({r["score"] for r in scored}) == len(scored), f"P3: empate en {category}"
            assert [r["place"] for r in scored] == list(range(1, len(scored) + 1)), "P3: lugares"
            assert all(r["place"] is None for r in rows[len(scored) :]), "P3: lugar sin puntaje"

    def read_medals(self) -> None:
        podiums = {p["category_id"]: p for p in self.call("GET", f"/tournaments/{self.tournament_id}/podiums", 200)}
        awards = self.call("GET", f"/tournaments/{self.tournament_id}/awards", 200)
        tournament = self.call("GET", f"/tournaments/{self.tournament_id}", 200)
        medal_counts = [0, 0, 0]
        for category, registrations in self.categories.items():
            rows = {r["registration_id"]: r for r in self.call("GET", f"/categories/{category}/poomsae-ranking", 200)}
            scored = sorted((r for r in registrations if r in self.scores), key=lambda r: -self.scores[r])
            expected = [rows[r]["athlete_id"] for r in scored[:3]] + [None] * (3 - len(scored[:3]))
            podium = podiums[category]
            got = [podium[kind]["id"] if podium[kind] else None for kind in ("gold", "silver", "bronze")]
            assert got == expected and podium["without_fight"] is False, f"P6: podio de {category} es {got}, debería ser {expected}"
            for position, athlete in enumerate(expected):
                medal_counts[position] += athlete is not None
            places = {a["registration_id"]: (a["place_min"], a["place_max"]) for a in awards if a["category_id"] == category}
            assert set(places) == set(registrations), f"P7: premiación de {category} sin todos los competidores"
            for registration in registrations:
                rank = scored.index(registration) + 1 if registration in scored else None
                assert places[registration] == (rank, rank), f"P7: lugar de {registration} es {places[registration]}, debería ser {rank}"
        ranking = self.call("GET", f"/tournaments/{self.tournament_id}/ranking", 200)
        got_medals = [sum(row[kind] for row in ranking) for kind in ("gold", "silver", "bronze")]
        points = sum(count * tournament[f"points_{kind}"] for count, kind in zip(medal_counts, ("gold", "silver", "bronze")))
        assert got_medals == medal_counts and sum(row["points"] for row in ranking) == points, f"P8: ranking {ranking}, medallas esperadas {medal_counts}"
        assert all(row["without_fight"] == 0 for row in ranking), f"P8: sin pelea en poomsae: {ranking}"

    def read_logs(self) -> None:
        for registration, previous in self.history.items():
            entries = self.call("GET", f"/registrations/{registration}/poomsae-score/corrections", 200)
            assert [e["previous_score"] for e in entries] == previous, f"P4: bitácora de {registration}"

    def finish(self) -> None:
        missing = [r for r in self.category_of if r not in self.scores and r not in self.absent]
        self.call("POST", f"/tournaments/{self.tournament_id}/finish", 409 if missing or self.finished else 200)
        self.finished = self.finished or not missing

    def run(self) -> None:
        for _ in range(STEPS):
            action = self.rng.choices(
                ["record", "correct", "wait", "read", "finish", "absent", "unabsent"], weights=[40, 25, 15, 15, 5, 12, 6]
            )[0]
            if action == "wait":
                minutes = self.rng.choice([1, 5, 10, 20, 31])
                self.advance_clock(minutes)
                self.now += minutes
            elif action == "finish":
                self.finish()
            else:
                method = {"record": "record", "correct": "correct", "read": "read_ranking", "absent": "mark_absent", "unabsent": "unmark_absent"}
                getattr(self, method[action])()
                if action == "read":
                    self.read_medals()
        self.read_ranking()
        self.read_medals()
        self.read_logs()
        self.finish()
        if not self.finished:
            free = iter(s for s in SCORE_POOL)
            for registration in [r for r in self.category_of if r not in self.scores and r not in self.absent]:
                score = next(s for s in free if not self.tied(registration, s))
                self.call("PUT", f"/registrations/{registration}/poomsae-score", 200, json={"score": score})
                self.scores[registration] = score
                self.recorded_at[registration] = self.now
            self.finish()
            assert self.finished, "P5: finish no pasó con todos los puntajes"
        self.read_medals()
        self.record()
        self.correct()
