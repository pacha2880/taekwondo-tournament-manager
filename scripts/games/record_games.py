import argparse
import gzip
import json
import os
import random
import sys
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

SECRET_KEY = "clave-del-juez-solo-para-comparar-0123456789"
ADMIN_PASSWORD = "clave-del-administrador-del-juez"
os.environ.update(SECRET_KEY=SECRET_KEY, ADMIN_PASSWORD=ADMIN_PASSWORD, CLOSING_EMAILS_WATCHER="off", ADMIN_USERNAME="admin", DATABASE_URL="sqlite:///:memory:")
os.environ.pop("FIREBASE_PROJECT_ID", None)

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import clock, models as m
from app.database import Base, get_db, get_session_factory
from app.main import app
from app.services import brackets, team, tournaments

REGISTRATION_OPENS = datetime(2025, 11, 1, 12, 0, tzinfo=timezone.utc)
TOURNAMENT_DAY = date(2026, 11, 15)
FIRST_NAMES = ["Ángel", "Álvaro", "Beatriz", "Ñusta", "Óscar", "Zoe", "ana", "Andrés", "Íker", "Luz", "Mateo", "Úrsula", "José", "Joselo"]
LAST_NAMES = ["Quispe", "Ñáñez", "Mamani", "Álvarez", "Zárate", "de la Cruz", "Choque", "Gutiérrez", "Núñez", "Vargas"]
CLUB_NAMES = ["Águila", "Zorros", "Ñandú", "aguila", "Tigres", "Dojang Central", "Éxito", "Dragón Rojo"]
CATEGORY_SIZES = [1, 1, 2, 2, 3, 3, 4, 5, 6, 7, 8, 9, 11, 16]
USUAL_WEIGH_INS = ["CLEARED"] * 14 + ["PENDING", "FAILED_FIRST", "SECOND_ALLOWED", "DISQUALIFIED"]
MOSTLY_FAILED_WEIGH_INS = ["CLEARED", "PENDING", "FAILED_FIRST", "DISQUALIFIED"]
TEAM_ROLES = {"table": ["CONTROL_TABLE"], "inspector": ["INSPECTOR"], "weigher": ["WEIGH_IN", "AWARDS"], "chief": ["ADMIN"], "inactive_table": ["CONTROL_TABLE"]}
NOT_ALLOWED = [None, "inspector", "weigher", "inactive_table", "unknown_user", "expired", "foreign_signature", "garbage", "without_expiry"]
BROKEN_BODIES = ["", "{", "[]", "null", '"hola"', "{}"]
ODD_NUMBERS = [None, "3", "tres", 1.5, 2.0, True, [], 2147483648, -2147483649, "", " 1 "]
ODD_PATH_IDS = ["abc", "0", "-1", "999999", "2147483648", "1.0", "1.5"]
PASSWORD_MARK = "clave:"
TEAM_USER = "team:"
FORM = "application/x-www-form-urlencoded"
NEW_USERNAMES = ["mesa1", "Mesa 2", "pesaje", "Ñusta", "jefe", "premios", "inspección 3", "🥋 área 1"]
NEW_PASSWORDS = ["contraseña-segura", "Clave con espacios ", "12345678", "🥋🥋🥋🥋🥋🥋🥋🥋", "a+b&c=d%20e", "x" * 128]
ODD_TEXTS = [None, "", 5, True, [], "x" * 200, "corta"]
ODD_ROLES = [None, [], "admin", ["ADMIN"], ["awards", "awards"], ["awards"] * 6, [1, "awards", None], ["awards", "awards", "x"], {}]
ODD_BOOLEANS = [0, 1, 2, 1.0, 1.5, "yes", "OFF", "si", "", " true ", [], "f"]


for table in Base.metadata.tables.values():
    if len(table.primary_key) == 1:
        table.dialect_options["sqlite"]["autoincrement"] = True


class FrozenClock:
    now = REGISTRATION_OPENS


clock.utc_now = lambda: FrozenClock.now


def token(who):
    if who == "garbage":
        return "esto-no-es-un-token"
    real_now = datetime.now(timezone.utc)
    payload = {"sub": "admin", "iat": real_now, "exp": real_now + timedelta(hours=8)}
    if who in TEAM_ROLES or who == "unknown_user":
        payload |= {"sub": who, "team": True}
    if who.startswith(TEAM_USER):
        payload |= {"sub": who.removeprefix(TEAM_USER), "team": True}
    if who == "expired":
        payload["exp"] = real_now - timedelta(minutes=5)
    if who == "without_expiry":
        del payload["exp"]
    return jwt.encode(payload, "otra-clave-que-no-es-la-del-servidor-123" if who == "foreign_signature" else SECRET_KEY, algorithm="HS256")


def readable_claims(access_token):
    claims = jwt.decode(access_token, SECRET_KEY, algorithms=["HS256"])
    issued_at, expires_at = claims.pop("iat"), claims.pop("exp")
    assert abs(issued_at - datetime.now(timezone.utc).timestamp()) < 5
    return claims | {"team": claims.get("team"), "starts": 0, "lasts": expires_at - issued_at}


def with_readable_token(body):
    return body | {"access_token": readable_claims(body["access_token"])} if isinstance(body, dict) and "access_token" in body else body


class HasherThatShowsThePassword:
    @staticmethod
    def hash(password):
        return PASSWORD_MARK + password

    @staticmethod
    def verify(password_hash, password):
        return password_hash == PASSWORD_MARK + password


class GameRecorder:
    kind = ""

    def __init__(self, seed):
        self.seed = seed
        self.rng = random.Random(seed)
        self.steps = []
        FrozenClock.now = REGISTRATION_OPENS
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        def test_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides = {get_db: test_db, get_session_factory: lambda: self.sessions}
        brackets.random = types.SimpleNamespace(Random=lambda: random.Random(self.rng.random()))
        self.client = TestClient(app)

    def read_tables(self):
        raw = self.engine.raw_connection()
        found = {}
        for table in Base.metadata.sorted_tables:
            cursor = raw.execute(f"select * from {table.name}")
            key = [i for i, column in enumerate(cursor.description) if table.columns[column[0]].primary_key]
            found[table.name] = {tuple(row[i] for i in key): list(row) for row in cursor.fetchall()}
        raw.close()
        return found

    @staticmethod
    def changes_between(before, after):
        saved, deleted = {}, {}
        for table, rows in after.items():
            new_rows = [row for key, row in rows.items() if before[table].get(key) != row]
            if new_rows:
                saved[table] = new_rows
            missing_keys = sorted(before[table].keys() - rows.keys())
            if missing_keys:
                deleted[table] = [key[0] if len(key) == 1 else list(key) for key in missing_keys]
        return {name: value for name, value in (("saved", saved), ("deleted", deleted)) if value}

    def call_unrecorded(self, method, path, body=None, accepted=(200, 201, 204)):
        response = self.client.request(method, f"/api/v1{path}", json=body, headers={"Authorization": f"Bearer {token('admin')}"})
        assert not accepted or response.status_code in accepted, (method, path, response.text)
        return response.json() if response.content else None

    def record(self, operation, method, path, who=None, **body):
        current = self.read_tables()
        step = {"operation": operation, "now": FrozenClock.now.isoformat().replace("+00:00", "Z"), "method": method, "path": f"/api/v1{path}", "who": who}
        unrecorded = self.changes_between(self.last_seen, current)
        if unrecorded:
            step["before"] = unrecorded
        headers = {"Authorization": f"Bearer {token(who)}"} if who else {}
        content = None
        if body:
            content = urlencode(body["form"]) if "form" in body else body["raw_body"] if "raw_body" in body else json.dumps(body["json"])
            step["body"] = content
            headers["Content-Type"] = "application/json"
            if "form" in body:
                headers["Content-Type"] = step["content_type"] = FORM
        response = self.client.request(method, f"/api/v1{path}", content=content, headers=headers)
        assert response.status_code < 500, (method, path, response.text)
        step["response"] = {"status": response.status_code, "body": with_readable_token(response.json())}
        self.last_seen = self.read_tables()
        effect = self.changes_between(current, self.last_seen)
        if effect:
            step["changes"] = effect
        self.steps.append(step)
        return response

    def build_structure(self, tournament, main):
        rng = self.rng
        groups = [("Básicos", m.Grade.KUP_10), ("Avanzados", m.Grade.KUP_4)] if main and rng.random() < 0.5 else [("Única", m.Grade.KUP_10)]
        tournament.grade_groups = [m.GradeGroup(position=i, name=name, from_grade=grade) for i, (name, grade) in enumerate(groups)]
        for group in tournament.grade_groups:
            if rng.random() < 0.5:
                group.poomsae_min_gold, group.poomsae_min_silver, group.poomsae_min_bronze = 8.0, 7.0, 6.0
        limits = [m.WeightLimit(gender=m.Gender.MALE, position=0, upper_limit=40)] if main else []
        tournament.age_divisions = [m.AgeDivision(position=0, name="Festival", from_age=0), m.AgeDivision(position=1, name="Cadete", from_age=10, weight_limits=limits)]

    def tournament(self, name, state):
        rng = self.rng
        tournaments.add_default_structure = lambda created: self.build_structure(created, state == "main")
        tournament = self.call_unrecorded("POST", "/tournaments", {"name": name, "date": TOURNAMENT_DAY.isoformat(), "location": "El Alto"})["id"]
        if state == "main" and rng.random() < 0.4:
            self.call_unrecorded("PATCH", f"/tournaments/{tournament}", {"points_gold": rng.randint(0, 9), "points_silver": rng.randint(0, 5), "points_bronze": rng.randint(0, 3), "points_without_fight": rng.randint(0, 3), "points_festival": rng.randint(0, 7)})
        for number in range(3, 3 + rng.choice([0, 0, 1, 2])):
            self.call_unrecorded("POST", f"/tournaments/{tournament}/areas", {"name": f"Área {number}", "color": "#000000"})
        if state != "draft":
            self.call_unrecorded("PATCH", f"/tournaments/{tournament}", {"registration_deadline": "2026-10-01T00:00:00Z"})
            self.call_unrecorded("POST", f"/tournaments/{tournament}/open-registration")
        return tournament

    def register_athletes(self, tournament):
        rng = self.rng
        weigh_ins = MOSTLY_FAILED_WEIGH_INS if rng.random() < 0.25 else USUAL_WEIGH_INS
        club_count = rng.randint(1, len(CLUB_NAMES))
        with self.sessions() as session:
            clubs = [m.Club(name=name) for name in rng.sample(CLUB_NAMES, club_count)]
            session.add_all(clubs)
            session.flush()
            club_weights = [rng.random() ** 2 + 0.05 for _ in clubs]
            categories = session.query(m.Category).filter_by(tournament_id=tournament).order_by(m.Category.id).all()
            areas = session.query(m.Area).filter_by(tournament_id=tournament).all()
            registrations = []
            for category in categories:
                if rng.random() < 0.1:
                    category.rounds_to_win = rng.choice([1, 3])
                if rng.random() < 0.2:
                    category.area_id = rng.choice(areas).id
                if rng.random() < 0.15:
                    continue
                for _ in range(rng.choice(CATEGORY_SIZES) if not (category.is_poomsae or category.is_festival) else rng.choice([1, 1, 2, 3, 4])):
                    athlete = m.Athlete(
                        name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                        birth_date=date(TOURNAMENT_DAY.year - max(category.min_age, 5), 6, 1),
                        gender=category.gender, grade=m.Grade.KUP_10, weight_kg=40,
                        club_id=rng.choices(clubs, club_weights)[0].id,
                    )
                    state = "NOT_REQUIRED" if category.is_poomsae or category.is_festival else rng.choice(weigh_ins)
                    registrations.append(m.Registration(athlete=athlete, category_id=category.id, weigh_in_status=m.WeighInStatus[state]))
            rng.shuffle(registrations)
            for registration in registrations:
                session.add(registration)
                session.flush()
            session.commit()

    def initial_password_hash(self, username):
        return "no-se-usa"

    def set_up(self):
        self.draft = self.tournament("Copa en borrador", "draft")
        self.open_tournament = self.tournament("Copa abierta", "registration_open")
        self.main = self.tournament("Copa principal", "main")
        self.register_athletes(self.main)
        with self.sessions() as session:
            for name, roles in TEAM_ROLES.items():
                session.add(m.TeamUser(username=name, password_hash=self.initial_password_hash(name), is_active=name != "inactive_table", role_rows=[m.TeamUserRole(role=m.TeamRole[role]) for role in roles]))
            session.commit()
            self.categories = [c.id for c in session.query(m.Category).filter_by(tournament_id=self.main)]
            self.draft_category = session.query(m.Category).filter_by(tournament_id=self.draft).first().id
        self.last_seen = self.read_tables()
        columns = {table.name: [column.name for column in table.columns] for table in Base.metadata.sorted_tables}
        self.initial_tables = {table: {"columns": columns[table], "rows": list(rows.values())} for table, rows in self.last_seen.items()}

    def start_the_tournament(self):
        rng = self.rng
        path = f"/tournaments/{self.main}/start"
        for who in rng.sample(NOT_ALLOWED, 2) + ["table"]:
            self.record("start_tournament", "POST", path, who)
        self.record("start_tournament", "POST", path, "admin")
        for reading, operation in (("podiums", "list_tournament_podiums"), ("ranking", "get_tournament_ranking")):
            for tournament in (self.main, self.draft, 999999):
                self.record(operation, "GET", f"/tournaments/{tournament}/{reading}")
        self.record("get_bracket", "GET", f"/categories/{self.categories[0]}/bracket")
        self.record("start_tournament", "POST", f"/tournaments/{rng.choice([self.draft, self.open_tournament, 999999])}/start", "admin")
        self.record("start_tournament", "POST", f"/tournaments/{rng.choice(ODD_PATH_IDS)}/start", "admin")
        if rng.random() < 0.3:
            FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(seconds=rng.choice([-1, 0, 1]))
            if self.record("start_tournament", "POST", path, "chief").status_code == 200:
                return
        self.call_unrecorded("POST", f"/tournaments/{self.main}/close-registration", accepted=(200, 409))
        assert self.record("start_tournament", "POST", path, rng.choice(["admin", "chief"])).status_code == 200
        self.record("start_tournament", "POST", path, "admin")

    def read_matches(self):
        with self.sessions() as session:
            return [
                {"id": c.id, "red": c.athlete_red_id, "blue": c.athlete_blue_id, "status": c.status.name, "rounds": len(c.round_scores),
                 "forfeited": c.forfeited_athlete_id, "ready": c.has_both_athletes and c.status == m.MatchStatus.PENDING, "phase": c.stored_phase.name,
                 "category": c.bracket.category_id}
                for c in session.query(m.Match).order_by(m.Match.id)
            ]

    def who_records(self):
        return self.rng.choice(["table", "table", "admin", "chief"])

    def record_round(self, match, who=None, **changes):
        rng = self.rng
        red, blue = rng.sample(range(0, 25), 2)
        payload = {"round_number": match["rounds"] + 1, "red_points": red, "blue_points": blue} | changes
        return self.record("create_round_score", "POST", f"/matches/{match['id']}/rounds", who or self.who_records(), json=payload)

    def forfeit(self, match, athlete=None, **extra):
        athlete = athlete or self.rng.choice([match["red"], match["blue"]])
        return self.record("forfeit_match", "POST", f"/matches/{match['id']}/forfeit", self.who_records(), json={"athlete_id": athlete} | extra)

    def undo_forfeit(self, match):
        return self.record("undo_forfeit", "DELETE", f"/matches/{match['id']}/forfeit", self.who_records())

    def read_something(self):
        choice = self.rng.random()
        if choice < 0.6:
            with_bracket = sorted({c["category"] for c in self.read_matches() if c["category"]})
            self.record("get_bracket", "GET", f"/categories/{self.rng.choice(with_bracket + self.categories[:1])}/bracket", self.rng.choice([None, None, "table", "admin"]))
        elif choice < 0.8:
            self.record("list_tournament_podiums", "GET", f"/tournaments/{self.main}/podiums")
        else:
            self.record("get_tournament_ranking", "GET", f"/tournaments/{self.main}/ranking")

    def bad_request(self, matches):
        rng = self.rng
        match = rng.choice(matches)
        operation, method, suffix, body = rng.choice([
            ("create_round_score", "POST", "rounds", {"round_number": 1, "red_points": 5, "blue_points": 3}),
            ("forfeit_match", "POST", "forfeit", {"athlete_id": match["red"] or 1}),
            ("undo_forfeit", "DELETE", "forfeit", None),
        ])
        path = f"/matches/{match['id']}/{suffix}"
        mistake = rng.choice(["permission", "path", "broken_body", "bad_field", "bad_field", "missing_field", "rule", "rule", "rule"])
        if mistake == "permission":
            self.record(operation, method, path, rng.choice(NOT_ALLOWED), **({"json": body} if body else {}))
        elif mistake == "path":
            self.record(operation, method, f"/matches/{rng.choice(ODD_PATH_IDS)}/{suffix}", "table", **({"json": body} if body else {}))
        elif body is None:
            self.undo_forfeit(match)
        elif mistake == "broken_body":
            self.record(operation, method, path, rng.choice(["table", "table", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "bad_field":
            field = rng.choice(list(body) + (["win_method"] if operation == "forfeit_match" else []))
            value = rng.choice(["points", "otro", None, 3]) if field == "win_method" else rng.choice(ODD_NUMBERS)
            self.record(operation, method, path, "table", json=body | {field: value, "campo_de_mas": 1})
        elif mistake == "missing_field":
            self.record(operation, method, path, "table", json={field: value for field, value in body.items() if rng.random() < 0.4})
        elif operation == "forfeit_match":
            self.forfeit(match, athlete=rng.choice([match["red"], match["blue"], 1, 999999]) or 1)
        else:
            self.record_round(match, **rng.choice([{"round_number": match["rounds"] or 1}, {"round_number": match["rounds"] + 2}, {"red_points": 4, "blue_points": 4}, {}, {"round_number": 0}, {"red_points": -3, "blue_points": -5}]))

    def unrecorded_event(self, matches):
        rng = self.rng
        choice = rng.random()
        if choice < 0.5:
            callable_matches = [c for c in matches if c["ready"] and not c["rounds"] and c["phase"] == "PENDING"]
            if callable_matches:
                match = rng.choice(callable_matches)
                self.call_unrecorded("POST", f"/matches/{match['id']}/call")
                if rng.random() < 0.7:
                    self.call_unrecorded("PUT", f"/matches/{match['id']}/inspection", {"red_inspected": True, "blue_inspected": rng.random() < 0.5})
        elif choice < 0.8:
            finished = [c for c in matches if c["status"] == "FINISHED" or c["forfeited"]]
            if finished:
                match = rng.choice(finished)
                winner = rng.choice([match["red"], match["blue"]])
                rounds = [{"red_points": 9, "blue_points": 1}] * 2 if winner == match["red"] else [{"red_points": 1, "blue_points": 9}] * 2
                body = {"round_scores": rounds} if rng.random() < 0.4 else {"round_scores": rounds[: rng.choice([0, 1, 2])], "win_method": rng.choice(["withdrawal", "disqualification"]), "winner_id": winner}
                self.call_unrecorded("POST", f"/matches/{match['id']}/corrections", body, accepted=(200, 409, 422))
        else:
            candidates = sorted({c["id"] for c in self.call_unrecorded("GET", f"/tournaments/{self.main}/exhibition-candidates")})
            if len(candidates) >= 2:
                self.call_unrecorded("POST", f"/tournaments/{self.main}/exhibition-brackets", {"athlete_ids": rng.sample(candidates, min(len(candidates), rng.randint(2, 5)))})

    def score_poomsae(self):
        rng = self.rng
        with self.sessions() as session:
            query = session.query(m.Registration).join(m.Category).filter(m.Category.tournament_id == self.main, m.Category.discipline == m.Discipline.POOMSAE)
            ids = [i.id for i in query.order_by(m.Registration.id)]
        for number in ids:
            if rng.random() < 0.15:
                self.call_unrecorded("PUT", f"/registrations/{number}/poomsae-absence", {"reason": "no_show"})
            else:
                self.call_unrecorded("PUT", f"/registrations/{number}/poomsae-score", {"score": round(rng.uniform(5, 9), 2)}, accepted=(200, 201, 422))

    def play(self):
        rng = self.rng
        forfeit_rate = rng.choice([0.05, 0.15, 0.4])
        most_steps = rng.randint(40, 160)
        poomsae_scored = False
        while len(self.steps) < most_steps:
            FrozenClock.now += timedelta(seconds=rng.randint(1, 90), microseconds=rng.randint(0, 999) * 1000)
            matches = self.read_matches()
            if not matches:
                break
            ready = [c for c in matches if c["ready"]]
            choice = rng.random()
            if not poomsae_scored and rng.random() < 0.05:
                self.score_poomsae()
                poomsae_scored = True
            if choice < 0.12:
                self.read_something()
            elif choice < 0.28:
                self.bad_request(matches)
            elif choice < 0.36:
                self.unrecorded_event(matches)
            elif choice < 0.42 and any(c["forfeited"] for c in matches):
                self.undo_forfeit(rng.choice([c for c in matches if c["forfeited"]]))
            elif not ready:
                break
            else:
                started = [c for c in ready if c["rounds"]]
                match = rng.choice(started if started and rng.random() < 0.6 else ready)
                if rng.random() < forfeit_rate:
                    self.forfeit(match, **rng.choice([{}, {}, {"win_method": "disqualification"}, {"win_method": "withdrawal"}]))
                else:
                    self.record_round(match)

    def close(self):
        self.record("list_tournament_podiums", "GET", f"/tournaments/{self.main}/podiums")
        self.record("get_tournament_ranking", "GET", f"/tournaments/{self.main}/ranking")
        for category in sorted({c["category"] for c in self.read_matches() if c["category"]})[:4]:
            self.record("get_bracket", "GET", f"/categories/{category}/bracket")
        for path, operation in ((f"/categories/{self.draft_category}/bracket", "get_bracket"), (f"/categories/{self.rng.choice(ODD_PATH_IDS)}/bracket", "get_bracket"),
                                (f"/tournaments/{self.rng.choice(ODD_PATH_IDS)}/podiums", "list_tournament_podiums"), (f"/tournaments/{self.rng.choice(ODD_PATH_IDS)}/ranking", "get_tournament_ranking")):
            self.record(operation, "GET", path)
        self.record("get_bracket", "GET", f"/categories/{self.draft_category}/bracket", self.rng.choice(["table", "admin", "garbage", "expired", "inactive_table"]))
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        matches = self.read_matches()
        if matches:
            match = self.rng.choice(matches)
            self.record_round(match)
            self.forfeit(match, athlete=match["red"] or 1)
            self.undo_forfeit(match)
        self.record("list_tournament_podiums", "GET", f"/tournaments/{self.main}/podiums")
        self.record("get_tournament_ranking", "GET", f"/tournaments/{self.main}/ranking")

    def record_game(self):
        self.set_up()
        self.start_the_tournament()
        self.play()
        self.close()
        self.engine.dispose()
        return {"seed": self.seed, "tournament_id": self.main, "tables": self.initial_tables, "steps": self.steps}


class TeamGameRecorder(GameRecorder):
    kind = "team-"

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"team-{seed}")
        self.passwords = {name: f"clave-de-{name}" for name in TEAM_ROLES}
        team._hasher = HasherThatShowsThePassword()

    def initial_password_hash(self, username):
        return PASSWORD_MARK + self.passwords[username]

    def read_team(self):
        with self.sessions() as session:
            return [{"id": user.id, "username": user.username, "is_active": user.is_active} for user in session.query(m.TeamUser).order_by(m.TeamUser.id)]

    def someone(self):
        return TEAM_USER + self.rng.choice(self.read_team())["username"]

    def who_records(self):
        return self.rng.choice(["table", "admin", self.someone(), self.someone()])

    def who_manages(self):
        return self.rng.choice(["admin", "admin", "admin", "chief"])

    def some_roles(self):
        roles = [role.value for role in m.TeamRole]
        return self.rng.sample(roles, self.rng.choice([1, 1, 2, 3, 5]))

    def log_in(self, username, password, **more):
        return self.record("login", "POST", "/auth/login", form={"username": username, "password": password} | more)

    def log_in_well(self):
        username = self.rng.choice(self.read_team())["username"]
        self.log_in(username, self.passwords[username])

    def log_in_badly(self):
        rng = self.rng
        username = rng.choice(list(TEAM_ROLES))
        password = self.passwords[username]
        mistake = rng.choice(["password", "password", "unknown", "admin", "case", "space", "field", "json", "empty"])
        if mistake == "password":
            self.log_in(username, rng.choice([password + " ", password.upper(), "admin"]))
        elif mistake == "unknown":
            self.log_in("nadie", password)
        elif mistake == "admin":
            self.log_in(rng.choice(["admin", "ADMIN"]), rng.choice(["admin", ADMIN_PASSWORD + "."]))
        elif mistake == "case":
            self.log_in(username.upper(), password)
        elif mistake == "space":
            self.log_in(f" {username}", password)
        elif mistake == "field":
            fields = {"username": username, "password": password}
            fields[rng.choice(list(fields))] = ""
            self.record("login", "POST", "/auth/login", form=fields)
        elif mistake == "json":
            self.record("login", "POST", "/auth/login", json={"username": username, "password": password})
        else:
            self.record("login", "POST", "/auth/login", form={})

    def identify(self):
        self.record("read_current_user", "GET", "/auth/me", self.rng.choice(["admin", self.someone(), self.someone(), self.someone()] + NOT_ALLOWED))

    def list_team(self):
        self.record("list_team_users", "GET", "/team-users", self.rng.choice([self.who_manages(), self.who_manages(), self.someone(), self.rng.choice(NOT_ALLOWED)]))

    def create_user(self):
        rng = self.rng
        taken = {user["username"].lower() for user in self.read_team()}
        username = rng.choice([name for name in NEW_USERNAMES if name.lower() not in taken] or NEW_USERNAMES)
        password = rng.choice(NEW_PASSWORDS)
        body = {"username": username, "password": password, "roles": self.some_roles()} | rng.choice([{}, {}, {"is_active": False, "id": 1}])
        if self.record("create_team_user", "POST", "/team-users", self.who_manages(), json=body).status_code == 201:
            self.passwords[username] = password

    def create_user_badly(self):
        rng = self.rng
        body = {"username": "no-se-crea", "password": NEW_PASSWORDS[0], "roles": ["awards"]}
        mistake = rng.choice(["taken", "taken", "permission", "broken_body", "missing_field", "fields", "fields", "fields"])
        if mistake == "taken":
            name = rng.choice([user["username"] for user in self.read_team() if user["username"].isascii()] + ["admin"])
            self.record("create_team_user", "POST", "/team-users", "admin", json=body | {"username": rng.choice([name, name.upper(), name.capitalize()])})
        elif mistake == "permission":
            self.record("create_team_user", "POST", "/team-users", rng.choice(NOT_ALLOWED), json=body)
        elif mistake == "broken_body":
            self.record("create_team_user", "POST", "/team-users", rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "missing_field":
            del body[rng.choice(list(body))]
            self.record("create_team_user", "POST", "/team-users", "admin", json=body)
        else:
            self.record("create_team_user", "POST", "/team-users", "admin", json={"username": rng.choice(ODD_TEXTS[:-1]), "password": rng.choice(ODD_TEXTS), "roles": rng.choice(ODD_ROLES)})

    def update_user(self, with_password=False):
        rng = self.rng
        user = rng.choice(self.read_team())
        changes = {"roles": self.some_roles(), "is_active": rng.random() < 0.7}
        body = {field: rng.choice([value, value, value, None]) for field, value in changes.items() if rng.random() < 0.6}
        if with_password:
            body["password"] = rng.choice(NEW_PASSWORDS)
        if self.record("update_team_user", "PATCH", f"/team-users/{user['id']}", self.who_manages(), json=body).status_code == 200 and with_password:
            self.passwords[user["username"]] = body["password"]

    def update_user_badly(self):
        rng = self.rng
        path = f"/team-users/{rng.choice(self.read_team())['id']}"
        mistake = rng.choice(["path", "path", "permission", "broken_body", "extra_field", "is_active", "is_active", "is_active", "fields", "fields"])
        if mistake == "path":
            self.record("update_team_user", "PATCH", f"/team-users/{rng.choice(ODD_PATH_IDS)}", "admin", json=rng.choice([{}, {"is_active": "x"}]))
        elif mistake == "permission":
            self.record("update_team_user", "PATCH", path, rng.choice(NOT_ALLOWED), json={"roles": ["admin"]})
        elif mistake == "broken_body":
            self.record("update_team_user", "PATCH", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "extra_field":
            self.record("update_team_user", "PATCH", path, "admin", json={"zeta": 1, "username": "otro", "is_active": rng.choice(ODD_BOOLEANS)})
        elif mistake == "is_active":
            self.record("update_team_user", "PATCH", path, "admin", json={"is_active": rng.choice(ODD_BOOLEANS)})
        else:
            self.record("update_team_user", "PATCH", path, "admin", json={"password": rng.choice(ODD_TEXTS), "roles": rng.choice(ODD_ROLES[1:])})

    def play_a_match(self):
        ready = [match for match in self.read_matches() if match["ready"]]
        if ready:
            match = self.rng.choice(ready)
            self.forfeit(match) if self.rng.random() < 0.2 else self.record_round(match)

    def let_time_pass(self):
        FrozenClock.now += timedelta(seconds=self.rng.randint(1, 90), microseconds=self.rng.randint(0, 999) * 1000)

    def use_every_operation_once(self):
        self.log_in("admin", ADMIN_PASSWORD, grant_type="password")
        self.identify()
        self.record("list_team_users", "GET", "/team-users", "admin")
        self.create_user()
        self.update_user()

    def play(self):
        rng = self.rng
        self.use_every_operation_once()
        slow = [self.create_user, lambda: self.update_user(with_password=True), self.log_in_well]
        quick = [self.identify, self.list_team, self.create_user_badly, self.update_user, self.update_user, self.update_user_badly, self.play_a_match, self.play_a_match]
        actions = rng.choices(quick, k=rng.randint(20, 45)) + rng.choices(slow, k=3) + [self.log_in_well, self.log_in_badly, self.log_in_badly]
        rng.shuffle(actions)
        for action in actions:
            self.let_time_pass()
            action()

    def close(self):
        self.record("list_team_users", "GET", "/team-users", "admin")
        self.record("get_tournament_ranking", "GET", f"/tournaments/{self.main}/ranking")


KINDS_OF_GAME = {"tournament": GameRecorder, "team": TeamGameRecorder}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("first", type=int)
    parser.add_argument("end", type=int)
    parser.add_argument("--kind", choices=KINDS_OF_GAME, default="tournament")
    arguments = parser.parse_args()
    arguments.destination.mkdir(parents=True, exist_ok=True)
    recorder = KINDS_OF_GAME[arguments.kind]
    for seed in range(arguments.first, arguments.end):
        game = recorder(seed).record_game()
        content = json.dumps(game, ensure_ascii=False, separators=(",", ":")).encode()
        (arguments.destination / f"{recorder.kind}{seed:06}.json.gz").write_bytes(gzip.compress(content, mtime=0))
    print(f"{arguments.end - arguments.first} torneos grabados en {arguments.destination}", file=sys.stderr)
