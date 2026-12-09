"""`Simulation` con las acciones de la 0.12.0: abandono y descalificación de la mesa en medio del combate, correcciones
del admin (válidas, inválidas y fuera de plazo) y el cierre de correcciones al terminar el torneo. Todo con su propio
`rng` para no cambiar lo que ya sortea cada semilla. Invariantes: `correction_invariants.py` (`C1`..`C5`) y `K1`."""

import random

from tests.simulation import correction_invariants as cinv
from tests.simulation import invariants as inv
from tests.simulation.reads import ReadingSimulation

ABANDON_RATE = 0.12
UNDO_ABANDON_RATE = 0.3
DISQUALIFY_RATE = 0.4
CORRECT_RATE = 0.2
LATE_RATE = 0.05  # la hora se adelanta lo bastante para que los resultados viejos pasen el plazo


class CorrectingSimulation(ReadingSimulation):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.corr_rng = random.Random(f"corrections-{self.spec.seed}")
        self.window = 30
        self.corrections_paused = False  # mientras se juega un retiro o abandono, que se puede deshacer a continuación

    def create_tournament(self) -> None:
        super().create_tournament()
        self.window = self.api.get(f"/tournaments/{self.tournament_id}")["correction_window_minutes"]
        assert self.window == 30, "C5: el plazo de correcciones no nace en 30 minutos"

    # --- Abandono y descalificación ---------------------------------------------------------------------------------

    def forfeit_payload(self, athlete_id: int) -> dict:
        if self.corr_rng.random() < DISQUALIFY_RATE:
            return {"athlete_id": athlete_id, "win_method": "disqualification"}
        return {"athlete_id": athlete_id}

    def forfeit(self, category_id: int, match: dict) -> None:
        self.corrections_paused = True
        try:
            super().forfeit(category_id, match)
        finally:
            self.corrections_paused = False

    def fight(self, match: dict) -> None:
        if self.corr_rng.random() >= ABANDON_RATE:
            return super().fight(match)
        self.corrections_paused = True
        try:
            self.abandon(match)
        finally:
            self.corrections_paused = False

    def abandon(self, match: dict) -> None:
        """Un round cargado y se va uno de los dos: el combate queda `finished` con su round, gana el rival."""
        path = f"/matches/{match['id']}"
        red_wins = self.corr_rng.random() < 0.5
        points = (self.corr_rng.randint(1, 15), 0) if red_wins else (0, self.corr_rng.randint(1, 15))
        self.api.post(f"{path}/rounds", {"round_number": 1, "red_points": points[0], "blue_points": points[1]}, expected=201)
        leaver = self.corr_rng.choice([match["athlete_red_id"], match["athlete_blue_id"]])
        method = self.corr_rng.choice(["withdrawal", "disqualification"])
        result = self.api.post(f"{path}/forfeit", {"athlete_id": leaver, "win_method": method})
        rival = match["athlete_blue_id"] if leaver == match["athlete_red_id"] else match["athlete_red_id"]
        got = (result["status"], result["winner_id"], result["win_method"], result["forfeited_athlete_id"], len(result["round_scores"]))
        assert got == ("finished", rival, method, leaver, 1), f"K2: abandono con rounds quedó {got}"
        self.api.post(f"{path}/forfeit", {"athlete_id": leaver}, expected=409)  # ya terminó
        if self.corr_rng.random() >= UNDO_ABANDON_RATE:
            return
        category_id = next((c for c, b in self.brackets.items() if any(m["id"] == match["id"] for m in b["matches"])), None)
        if category_id is None:  # llave de exhibición: no está en `self.brackets`
            return
        bracket = self.refresh(category_id)
        following = next((m for m in bracket["matches"] if m["id"] == match["next_match_id"]), None)
        can_undo = following is None or (following["status"] == "pending" and not following["round_scores"])
        undone = self.api.call("DELETE", f"{path}/forfeit", expected=200 if can_undo else 409)
        if can_undo:
            got = (undone["status"], undone["winner_id"], undone["win_method"], undone["forfeited_athlete_id"], len(undone["round_scores"]))
            assert got == ("pending", None, None, None, 1), f"K3: deshacer un abandono con rounds dejó {got}"
            winner = match["athlete_red_id"] if red_wins else match["athlete_blue_id"]
            finish = (6, 0) if winner == match["athlete_red_id"] else (0, 6)
            self.api.post(f"{path}/rounds", {"round_number": 2, "red_points": finish[0], "blue_points": finish[1]}, expected=201)

    # --- Correcciones -------------------------------------------------------------------------------------------------

    def refresh(self, category_id: int) -> dict:
        bracket = super().refresh(category_id)
        if self.corr_rng.random() < LATE_RATE:
            self.clock.advance(minutes=self.window + 1)
        if not self.corrections_paused and self.corr_rng.random() < CORRECT_RATE:
            self.correct_some_match(category_id, bracket)
            bracket = super().refresh(category_id)
        return bracket

    def random_body(self, match: dict) -> dict:
        kind = self.corr_rng.choice(["points", "points", "withdrawal", "disqualification", "tie", "wrong_winner"])
        sides = [a for a in (match["athlete_red_id"], match["athlete_blue_id"]) if a is not None]
        winner = self.corr_rng.choice(sides) if sides else 1
        loser_rounds = self.corr_rng.choice([0, 1])
        red_wins = winner == match["athlete_red_id"]

        def round_won_by(red_won: bool) -> dict:
            low, high = self.corr_rng.randint(0, 10), self.corr_rng.randint(11, 20)
            return {"red_points": high, "blue_points": low} if red_won else {"red_points": low, "blue_points": high}

        decided = [round_won_by(not red_wins) for _ in range(loser_rounds)] + [round_won_by(red_wins) for _ in range(2)]
        if kind == "points":
            return {"round_scores": decided}
        if kind in ("withdrawal", "disqualification"):
            return {"round_scores": decided[: self.corr_rng.randint(0, len(decided))], "win_method": kind, "winner_id": winner}
        if kind == "tie":
            return {"round_scores": [{"red_points": 7, "blue_points": 7}] + decided}
        other = [a for a in sides if a != winner]
        return {"round_scores": decided, "winner_id": other[0] if other else 999999}

    def correct_some_match(self, category_id: int, bracket: dict) -> None:
        candidates = [m for m in bracket["matches"] if cinv.is_correctable(m)]
        others = [m for m in bracket["matches"] if not cinv.is_correctable(m)]
        pool = candidates if candidates and (not others or self.corr_rng.random() < 0.8) else others
        if not pool:
            return
        match = self.corr_rng.choice(pool)
        path = f"/matches/{match['id']}"
        next_match = next((m for m in bracket["matches"] if m["id"] == match["next_match_id"]), None)
        body = self.random_body(match)
        before = self.api.get(f"{path}/corrections")
        previous = cinv.snapshot(match)
        expected = cinv.expected_status_code(match, next_match, body, self.clock.now, self.window)

        result = self.api.post(f"{path}/corrections", body, expected=expected)

        if expected == 200:
            cinv.check_result(result, cinv.expected_result(match, body), match["finished_at"])
            cinv.check_log(self.api.get(f"{path}/corrections"), before, previous, match["id"])
        else:
            unchanged = self.api.get(path)
            assert cinv.snapshot(unchanged) == previous, f"C1: una corrección rechazada ({expected}) cambió el combate {match['id']}"
            cinv.check_log(self.api.get(f"{path}/corrections"), before, None, match["id"])

    # --- Cierre -------------------------------------------------------------------------------------------------------

    def finish(self) -> None:
        super().finish()
        corrected = next((m for b in self.brackets.values() for m in b["matches"] if cinv.is_correctable(m)), None)
        if corrected:
            body = {"round_scores": [{"red_points": 9, "blue_points": 3}] * 2}
            self.api.post(f"/matches/{corrected['id']}/corrections", body, expected=409)  # C6: `finish` cierra las correcciones
            self.api.get(f"/matches/{corrected['id']}/corrections")
