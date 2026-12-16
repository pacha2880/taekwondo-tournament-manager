import datetime
import random

ORGANIZER = "organizador@torneo.test"
FINAL_STATUSES = {"sent", "failed", "held"}


class ClosingEmailsSimulation:
    def __init__(self, seed: int, client, clock, make_account, link_athlete, run_lap, mailer, set_organizer):
        self.rng = random.Random(f"closing-emails-{seed}")
        self.client = client
        self.clock = clock
        self.make_account = make_account
        self.link_athlete = link_athlete
        self.run_lap = run_lap
        self.mailer = mailer
        self.has_organizer = self.rng.random() < 0.7
        set_organizer(ORGANIZER if self.has_organizer else None)
        self.email_of_account: dict[int, str] = {}
        self.active_by_email: dict[str, bool] = {}
        self.athletes: dict[int, dict] = {}
        self.tournaments: dict[int, dict] = {}

    def call(self, method: str, path: str, expected: int = 200, **kwargs):
        resp = self.client.request(method, f"/api/v1{path}", **kwargs)
        assert resp.status_code < 500, f"E6: {method} {path} → {resp.status_code}"
        assert resp.status_code == expected, f"{method} {path} → {resp.status_code} (esperado {expected}): {resp.text[:200]}"
        return resp.json() if resp.content else None

    def now(self) -> datetime.datetime:
        return self.clock.utc_now().replace(tzinfo=None)

    def setup(self) -> None:
        for index in range(self.rng.randint(1, 4)):
            email = f"cuenta{index}@correo.test"
            active = self.rng.random() < 0.8
            self.email_of_account[self.make_account(email, f"Instructor {index}", active)] = email
            self.active_by_email[email] = active
        for number in range(self.rng.randint(1, 3)):
            deadline = self.now() + datetime.timedelta(days=self.rng.randint(3, 20), hours=self.rng.randint(0, 23))
            created = self.call("POST", "/tournaments", 201, json={"name": f"Torneo Sim {number}", "date": "2026-11-15", "location": f"Sede {number}"})
            self.call("PATCH", f"/tournaments/{created['id']}", json={"registration_deadline": deadline.isoformat() + "Z"})
            self.call("POST", f"/tournaments/{created['id']}/open-registration")
            self.tournaments[created["id"]] = {"deadline": deadline, "due": False, "registered": set(), "snapshot": None}
        club = self.call("POST", "/clubs", 201, json={"name": "Club Sim"})
        for index in range(self.rng.randint(3, 12)):
            self.create_athlete(index, club["id"])

    def create_athlete(self, index: int, club_id: int) -> None:
        profile = {
            "name": f"Atleta{index:03d}Q",
            "ci": str(9100000 + index),
            "birth_date": datetime.date(self.rng.randint(2005, 2016), self.rng.randint(1, 12), self.rng.randint(1, 28)).isoformat(),
            "gender": self.rng.choice(["male", "female"]),
            "grade": self.rng.choice(["kup_10", "kup_8", "kup_6", "kup_4", "kup_2", "dan"]),
            "weight_kg": round(self.rng.uniform(20, 90), 1),
            "club_id": club_id,
        }
        athlete = self.call("POST", "/athletes", 201, json=profile)
        owner = self.rng.choice([None, *self.email_of_account])
        if owner is not None:
            self.link_athlete(athlete["id"], owner)
        self.athletes[athlete["id"]] = {"name": profile["name"], "ci": profile["ci"], "birth": profile["birth_date"], "weight": f"{profile['weight_kg']} kg", "owner": owner}
        for tournament_id, tournament in self.tournaments.items():
            if self.rng.random() < 0.6:
                eligible = self.call("GET", f"/athletes/{athlete['id']}/eligible-categories", params={"tournament_id": tournament_id})
                if eligible:
                    self.call("POST", "/registrations", 201, json={"athlete_id": athlete["id"], "category_id": eligible[0]["id"]})
                    tournament["registered"].add(athlete["id"])

    def update_due(self) -> None:
        for tournament in self.tournaments.values():
            tournament["due"] = tournament["due"] or tournament["deadline"] <= self.now()

    def lap(self) -> None:
        self.mailer.fail_probability = self.rng.choice([0, 0, 0.3, 1])
        self.run_lap(self.mailer if self.rng.random() < 0.7 else None)
        self.update_due()
        self.check_outboxes()

    def expected_athlete_ids_by_recipient(self, tournament_id: int) -> dict[str, set[int]]:
        expected: dict[str, set[int]] = {}
        for athlete_id in self.tournaments[tournament_id]["registered"]:
            owner = self.athletes[athlete_id]["owner"]
            if owner is not None:
                expected.setdefault(self.email_of_account[owner], set()).add(athlete_id)
        return expected

    def check_outboxes(self) -> None:
        for tournament_id, tournament in self.tournaments.items():
            emails = self.call("GET", f"/tournaments/{tournament_id}/outbox")
            if not tournament["due"]:
                assert emails == [], f"E1: el torneo {tournament_id} no venció y ya tiene correos: {emails}"
                continue
            expected = self.expected_athlete_ids_by_recipient(tournament_id)
            by_recipient = {}
            for email in emails:
                assert email["to_email"] not in by_recipient, f"E1: el torneo {tournament_id} tiene dos correos para {email['to_email']}"
                by_recipient[email["to_email"]] = email
                assert email["status"] in {"pending", *FINAL_STATUSES}, f"estado inesperado {email['status']}"
            organizer = {ORGANIZER} if self.has_organizer and expected else set()
            expected_accounts = {recipient: ids for recipient, ids in expected.items() if self.active_by_email[recipient]}
            assert set(by_recipient) == set(expected_accounts) | organizer, f"E1: torneo {tournament_id}: destinatarios {sorted(by_recipient)} ≠ {sorted(set(expected_accounts) | organizer)}"
            for recipient, athlete_ids in expected_accounts.items():
                self.check_list(by_recipient[recipient], athlete_ids)
            if organizer:
                everyone = {athlete_id for ids in expected.values() for athlete_id in ids}
                self.check_list(by_recipient[ORGANIZER], everyone)
            for email in emails:
                self.check_private_data(email)
            ids = [email["id"] for email in emails]
            assert tournament["snapshot"] in (None, ids), f"E4: la bandeja del torneo {tournament_id} cambió: {tournament['snapshot']} → {ids}"
            tournament["snapshot"] = ids
        sent = [(to, subject) for to, subject, _ in self.mailer.sent]
        assert len(sent) == len(set(sent)), f"E5: un correo salió más de una vez: {sorted(sent)}"

    def check_list(self, email: dict, athlete_ids: set[int]) -> None:
        body = email["body"]
        for athlete_id, athlete in self.athletes.items():
            listed = athlete["name"] in body
            assert listed == (athlete_id in athlete_ids), (
                f"E2: el correo a {email['to_email']} {'no lista' if not listed else 'lista de más a'} {athlete['name']} "
                f"(esperados: {sorted(self.athletes[i]['name'] for i in athlete_ids)})"
            )

    def check_private_data(self, email: dict) -> None:
        text = email["subject"] + email["body"]
        for athlete in self.athletes.values():
            for secret in (athlete["ci"], athlete["birth"], athlete["weight"]):
                assert secret not in text, f"E3: el correo a {email['to_email']} lleva {secret} de {athlete['name']}"

    def advance_time(self) -> None:
        action = self.rng.choice(["wait", "wait", "close"])
        open_ones = [tid for tid, t in self.tournaments.items() if not t["due"]]
        if action == "close" and open_ones:
            tournament_id = self.rng.choice(open_ones)
            self.call("POST", f"/tournaments/{tournament_id}/close-registration")
            self.tournaments[tournament_id]["deadline"] = self.now()
        else:
            self.clock.advance(hours=self.rng.randint(1, 120))

    def run(self) -> None:
        self.setup()
        for _ in range(self.rng.randint(4, 10)):
            self.advance_time()
            self.update_due()
            for _ in range(self.rng.choice([1, 1, 2])):
                self.lap()
        self.clock.advance(days=60)
        self.update_due()
        self.mailer.fail_probability = 0
        self.lap()
        self.lap()
