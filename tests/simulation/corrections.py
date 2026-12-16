import random

from tests.simulation import correction_invariants as cinv
from tests.simulation import invariants as inv
from tests.simulation.reads import ReadingSimulation

ABANDON_RATE = 0.12
UNDO_ABANDON_RATE = 0.3
DISQUALIFY_RATE = 0.4
CORRECT_RATE = 0.2
LATE_ENOUGH_FOR_OLD_RESULTS_TO_PASS_THE_WINDOW_RATE = 0.05


class CorrectingSimulation(ReadingSimulation):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.corr_rng = random.Random(f"corrections-{self.spec.seed}")
        self.window = 30
        self.corrections_paused_while_a_forfeit_may_be_undone = False

    def create_tournament(self) -> None:
        super().create_tournament()
        self.window = self.api.get(f"/tournaments/{self.tournament_id}")["correction_window_minutes"]
        assert self.window == 30, "C5: el plazo de correcciones no nace en 30 minutos"

    def forfeit_payload(self, athlete_id: int) -> dict:
        if self.corr_rng.random() < DISQUALIFY_RATE:
            return {"athlete_id": athlete_id, "win_method": "disqualification"}
        return {"athlete_id": athlete_id}

    def fight(self, match: dict) -> None:
        if self.corr_rng.random() >= ABANDON_RATE:
            return super().fight(match)
        self.abandon(match)

    def after_undo(self, undone: dict) -> None:
        rounds_a_correction_left = undone["round_scores"]
        if not rounds_a_correction_left:
            return
        red_wins = sum(r["red_points"] > r["blue_points"] for r in rounds_a_correction_left)
        blue_wins = len(rounds_a_correction_left) - red_wins
        red_leads = red_wins >= blue_wins
        number = len(rounds_a_correction_left)
        while max(red_wins, blue_wins) < inv.ROUNDS_TO_WIN:
            number += 1
            score = {"red_points": 9, "blue_points": 1} if red_leads else {"red_points": 1, "blue_points": 9}
            self.api.post(f"/matches/{undone['id']}/rounds", {"round_number": number, **score}, expected=201)
            red_wins, blue_wins = red_wins + red_leads, blue_wins + (not red_leads)

    def abandon(self, match: dict) -> None:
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
        self.api.post(f"{path}/forfeit", {"athlete_id": leaver}, expected=409)
        if self.corr_rng.random() >= UNDO_ABANDON_RATE:
            return
        category_id = next((c for c, b in self.brackets.items() if any(m["id"] == match["id"] for m in b["matches"])), None)
        exhibition_bracket_outside_self_brackets = category_id is None
        if exhibition_bracket_outside_self_brackets:
            return
        bracket = self.refresh(category_id)
        following = next((m for m in bracket["matches"] if m["id"] == match["next_match_id"]), None)
        current_maybe_corrected = self.api.get(path)
        can_undo = inv.is_undoable_forfeit(current_maybe_corrected, following)
        undone = self.api.call("DELETE", f"{path}/forfeit", expected=200 if can_undo else 409)
        if can_undo:
            got = (undone["status"], undone["winner_id"], undone["win_method"], undone["forfeited_athlete_id"], len(undone["round_scores"]))
            assert got == ("pending", None, None, None, len(current_maybe_corrected["round_scores"])), f"K3: deshacer un abandono con rounds dejó {got}"
            self.after_undo(undone)
