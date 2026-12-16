import random

from tests.simulation import read_invariants as inv
from tests.simulation.driver import Simulation

READ_CHECK_RATE = 0.1
MATCHES_START_AT = "2027-05-10T13:00:00Z"


class ReadingSimulation(Simulation):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read_rng = random.Random(f"reads-{self.spec.seed}")

    def create_tournament(self) -> None:
        super().create_tournament()
        url = f"/tournaments/{self.tournament_id}"
        self.api.call("PATCH", url, json={"matches_start_at": MATCHES_START_AT})
        self.anon.get(f"{url}/live", expected=404)
        self.duration = self.api.get(url)["match_duration_minutes"]

    def start(self) -> None:
        super().start()
        queued = self.check_reads_and_count_queued()
        assert queued or not self.brackets, "R2: `start` no armó ninguna cola y hay llaves: las lecturas de cola serían vacías"

    def refresh(self, category_id: int) -> dict:
        bracket = super().refresh(category_id)
        if self.read_rng.random() < READ_CHECK_RATE:
            self.check_reads_and_count_queued()
        return bracket

    def finish(self) -> None:
        self.check_reads_and_count_queued()
        super().finish()
        self.check_reads_and_count_queued()

    def check_reads_and_count_queued(self) -> int:
        url = f"/tournaments/{self.tournament_id}"
        board = self.anon.get(f"{url}/live")
        inv.check_no_private_data(board, "/live")
        inv.check_live_board(board, "/live")
        queued = 0
        for area in board["areas"]:
            rows = self.anon.get(f"/areas/{area['id']}/queue")
            queued += len(rows)
            inv.check_no_private_data(rows, f"cola del área {area['id']}")
            inv.check_queue_estimates(rows, self.duration, f"cola del área {area['id']}")
        athlete_id = self.read_rng.choice(sorted(self.registrations))
        rows = self.anon.get(f"{url}/athletes/{athlete_id}/matches")
        inv.check_no_private_data(rows, f"combates del atleta {athlete_id}")
        inv.check_my_matches(rows, f"combates del atleta {athlete_id}", athlete_id=athlete_id)
        club_id = self.read_rng.choice(self.club_ids)
        club_name = self.spec.clubs[self.club_ids.index(club_id)]
        rows = self.anon.get(f"{url}/clubs/{club_id}/matches")
        inv.check_no_private_data(rows, f"combates del club {club_id}")
        inv.check_my_matches(rows, f"combates del club {club_id}", club_name=club_name)
        return queued
