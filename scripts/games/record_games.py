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
from app.services import brackets, live_board, live_stream, team, tournaments
from app.services.category_structure import add_default_structure
from closing_emails_lap import configure, run_lap
from google_stand_in import FAMILY_USER, Google, id_token
from live_streams import messages_in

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
DAY_TEXTS = ["2026-11-15", "2026-12-06", "2026-11-15T00:00:00", "2027-02-14 00:00Z", "2026-10-02", "2028-02-29", 1794700800, "1794700800000"]
ODD_DAYS = ["2026-02-30", "2026-1-5", "", "20261115", "mañana", "2026-11-15T10:00:00", "0000-01-01", " 2026-11-15", True, [], 86401, 1.5, 253402300800000]
MOMENT_TEXTS = ["2026-11-15T09:00:00-04:00", "2026-11-15 13:00Z", "2026-11-15t13:00:00.1234567z", "2026-11-15T13:00:00,25+0530", "2026-09-30T20:00:00-04:00", 1794747600, "1794747600.5", 20000000001, 1.1234567, "-5"]
ODD_MOMENTS = ["2026-11-15T13:00:00", "2026-11-15", "2026-02-30T13:00:00Z", "2026-11-15T24:00:00Z", "2026-11-15T13:00:00+24:00", "2026-11-15T13:00:00-04", "", "1e3", "ya", True, {}, "0000-01-01T00:00:00Z", 253402300800000]
TOURNAMENT_NAMES = ["Copa Ñandú", "  Copa Illimani ", "🥋 Open", "x" * 150, "copa principal"]
ODD_TOURNAMENT_TEXTS = [None, "", "   ", 5, [], "x" * 151, " " + "y" * 151]
STRUCTURE_NAMES = ["Básicos", "básicos", " Medios ", "Élite", "Juvenil", "Máster", "Pre Junior", "🥋"]
ODD_WEIGHTS = [None, "x", "", 40.05, "1,5", [], "inf", "0x10", 0, -3]
ODD_PERSON_WEIGHTS = [*ODD_WEIGHTS, -0.05, 300.1, 300.05, 400, "nan"]
ODD_SCORES = ["x", 10.1, -1, 9.12345, [], "nan"]
ODD_QUERY_NUMBERS = ["", "x", "1.5", "2147483648", "1.0", "0", "999999"]
NEW_CLUB_NAMES = ["Cóndores", "  Halcones ", "cóndores", "🥋 Dojang", "Tigres del Sur", "Club " + "x" * 115]
AREA_NAMES = ["Área 1", "Área 2", "Área 3", "Área 4", " Área 5 ", "área 1", "Tatami central", "🥋 Norte", "x" * 60]
AREA_COLORS = ["#1E88E5", "#e53935", "#FfB300", "#000000"]
ODD_AREA_COLORS = [None, "", "1E88E5", "#12345", "#12345g", "#1234567", " #123456", "#123456\n", "rojo", 5, []]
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


def readable_body(response):
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        return messages_in(response.text)
    return with_readable_token(response.json()) if response.content else None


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

    def token_of(self, who):
        return token(who)

    def record(self, operation, method, path, who=None, **body):
        current = self.read_tables()
        step = {"operation": operation, "now": FrozenClock.now.isoformat().replace("+00:00", "Z"), "method": method, "path": f"/api/v1{path}", "who": who}
        unrecorded = self.changes_between(self.last_seen, current)
        if unrecorded:
            step["before"] = unrecorded
        headers = {"Authorization": f"Bearer {self.token_of(who)}"} if who else {}
        content = None
        if body:
            content = urlencode(body["form"]) if "form" in body else body["raw_body"] if "raw_body" in body else json.dumps(body["json"])
            step["body"] = content
            headers["Content-Type"] = "application/json"
            if "form" in body:
                headers["Content-Type"] = step["content_type"] = FORM
        response = self.client.request(method, f"/api/v1{path}", content=content, headers=headers)
        assert response.status_code < 500, (method, path, response.text)
        step["response"] = {"status": response.status_code, "body": readable_body(response)}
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
                    registrations.append(m.Registration(athlete=athlete, category_id=category.id, club_id=athlete.club_id, weigh_in_status=m.WeighInStatus[state]))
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


class StructureGameRecorder(GameRecorder):
    kind = "structure-"

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"structure-{seed}")

    def register_athletes(self, tournament):
        super().register_athletes(tournament)
        rng = self.rng
        with self.sessions() as session:
            clubs = session.query(m.Club).order_by(m.Club.id).all()
            account = m.Account(firebase_uid="familia-inventada", email="familia@example.com", name="Familia inventada", created_at=FrozenClock.now.replace(tzinfo=None))
            session.add(account)
            session.flush()
            for number in range(rng.randint(10, 25)):
                session.add(m.Athlete(
                    name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                    ci=f"{7000000 + number}" if rng.random() < 0.5 else None,
                    birth_date=date(TOURNAMENT_DAY.year - rng.choice([5, 9, 10, 10, 11, 14, 15, 18, 35]), rng.choice([1, 12]), rng.choice([1, 31])),
                    gender=rng.choice(list(m.Gender)), grade=rng.choice(list(m.Grade)), weight_kg=rng.choice([20.5, 39.9, 40, 40, 40.1, 47.3, 80]),
                    height_cm=rng.choice([None, 152]), club_id=rng.choice(clubs).id, account_id=rng.choice([None, None, account.id]),
                ))
                session.flush()
            session.commit()

    def set_up(self):
        super().set_up()
        tournaments.add_default_structure = add_default_structure

    def read_ids(self, model, **filters):
        with self.sessions() as session:
            return [row.id for row in session.query(model).filter_by(**filters).order_by(model.id)]

    def some_tournament(self):
        return self.rng.choice(self.read_ids(m.Tournament))

    def draft_tournament(self):
        return self.rng.choice(self.read_ids(m.Tournament, stored_status=m.TournamentStatus.DRAFT) or self.read_ids(m.Tournament))

    def some_category(self):
        rng = self.rng
        with_people = sorted({category for category, in self.rows_of(m.Registration.category_id)})
        return rng.choice([rng.choice(with_people or self.categories), rng.choice(self.read_ids(m.Category))])

    def rows_of(self, *columns):
        with self.sessions() as session:
            return session.query(*columns).all()

    def who_manages(self):
        return self.rng.choice(["admin", "admin", "admin", "admin", "chief", "chief", "chief", self.rng.choice(NOT_ALLOWED + ["table"])])

    def who_reads(self):
        return self.rng.choice([None, None, None, "table", "admin", "admin", "chief", self.rng.choice(NOT_ALLOWED)])

    def read_tournament(self):
        rng = self.rng
        choice = rng.choice(["list", "one", "one", "structure", "structure"])
        if choice == "list":
            return self.record("list_tournaments", "GET", "/tournaments", self.who_reads())
        number = self.some_tournament() if rng.random() < 0.85 else rng.choice(ODD_PATH_IDS)
        if choice == "one":
            return self.record("get_tournament", "GET", f"/tournaments/{number}", self.who_reads())
        return self.record("get_category_structure", "GET", f"/tournaments/{number}/category-structure", self.who_reads())

    def list_categories(self):
        rng = self.rng
        filters = {"tournament_id": rng.choice([self.main, self.main, self.open_tournament, self.draft])}
        if rng.random() < 0.2:
            del filters["tournament_id"]
        if rng.random() < 0.6:
            filters["has_registrants"] = rng.choice(["true", "false", "YES", "0"])
        if rng.random() < 0.3:
            filters["gender"] = rng.choice(["male", "female"])
        if rng.random() < 0.3:
            filters["discipline"] = rng.choice(["sparring", "poomsae"])
        if rng.random() < 0.2:
            filters["grade_group_id"] = rng.choice(self.read_ids(m.GradeGroup))
        if rng.random() < 0.15:
            name = rng.choice(["tournament_id", "grade_group_id", "gender", "discipline", "has_registrants"])
            filters[name] = rng.choice(ODD_QUERY_NUMBERS) if name.endswith("_id") else rng.choice(["", "MALE", "si", "otro"])
        self.record("list_categories", "GET", f"/categories?{urlencode(filters)}" if filters else "/categories", self.who_reads())

    def read_category(self):
        rng = self.rng
        number = self.some_category() if rng.random() < 0.9 else rng.choice(ODD_PATH_IDS)
        operation, suffix = rng.choice([("get_category", ""), ("list_category_registrants", "/registrants"), ("list_category_registrants", "/registrants"), ("list_eligible_athletes", "/eligible-athletes"), ("list_eligible_athletes", "/eligible-athletes")])
        self.record(operation, "GET", f"/categories/{number}{suffix}", self.who_manages() if operation == "list_eligible_athletes" else self.who_reads())

    def create(self):
        rng = self.rng
        body = {"name": rng.choice(TOURNAMENT_NAMES), "date": rng.choice(DAY_TEXTS), "location": rng.choice(["La Paz", " Santa Cruz "])} | rng.choice([{}, {}, {"status": "finished", "id": 1}])
        self.record("create_tournament", "POST", "/tournaments", rng.choice(["admin", "chief"]), json=body)

    def create_badly(self):
        rng = self.rng
        body = {"name": "No se crea", "date": "2026-11-15", "location": "La Paz"}
        mistake = rng.choice(["permission", "broken_body", "missing_field", "fields", "fields"])
        if mistake == "permission":
            self.record("create_tournament", "POST", "/tournaments", rng.choice(NOT_ALLOWED + ["table"]), json=body)
        elif mistake == "broken_body":
            self.record("create_tournament", "POST", "/tournaments", rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "missing_field":
            del body[rng.choice(list(body))]
            self.record("create_tournament", "POST", "/tournaments", "admin", json=body)
        else:
            self.record("create_tournament", "POST", "/tournaments", "admin", json={"name": rng.choice(ODD_TOURNAMENT_TEXTS), "date": rng.choice(ODD_DAYS + [None]), "location": rng.choice(["La Paz", *ODD_TOURNAMENT_TEXTS])})

    def future_deadline(self):
        moment = FrozenClock.now + timedelta(days=self.rng.choice([1, 5, 20, 60]), microseconds=self.rng.choice([0, 0, 1]))
        return moment.isoformat()

    def update(self):
        rng = self.rng
        values = {
            "points_gold": rng.randint(0, 1000), "points_festival": rng.randint(0, 9), "matches_start_at": rng.choice([*MOMENT_TEXTS, None]), "match_duration_minutes": rng.randint(1, 60),
            "correction_window_minutes": rng.randint(1, 240), "name": rng.choice(TOURNAMENT_NAMES), "date": rng.choice(DAY_TEXTS), "location": "Sucre",
            "registration_deadline": rng.choice([self.future_deadline(), self.future_deadline(), self.future_deadline(), None, *MOMENT_TEXTS[:5]]),
        }
        names = rng.sample(list(values), rng.choice([0, 1, 1, 1, 2, 2, 3]))
        self.record("update_tournament", "PATCH", f"/tournaments/{self.some_tournament()}", self.who_manages(), json={name: values[name] for name in names})

    def update_badly(self):
        rng = self.rng
        path = f"/tournaments/{self.some_tournament()}"
        mistake = rng.choice(["path", "broken_body", "extra_field", "empty", "fields", "fields", "fields"])
        if mistake == "path":
            self.record("update_tournament", "PATCH", f"/tournaments/{rng.choice(ODD_PATH_IDS)}", "admin", json=rng.choice([{}, {"name": ""}, {"name": None}]))
        elif mistake == "broken_body":
            self.record("update_tournament", "PATCH", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "extra_field":
            self.record("update_tournament", "PATCH", path, "admin", json={"status": "finished", "points_bronze": rng.choice([1, -1, 1001])})
        elif mistake == "empty":
            self.record("update_tournament", "PATCH", path, "admin", json={name: None for name in rng.sample(["location", "date", "name", "points_silver", "match_duration_minutes"], 2)})
        else:
            odd = {"date": rng.choice(ODD_DAYS), "matches_start_at": rng.choice(ODD_MOMENTS), "registration_deadline": rng.choice(ODD_MOMENTS), "name": rng.choice(ODD_TOURNAMENT_TEXTS[1:]), "points_gold": rng.choice(ODD_NUMBERS[1:]), "match_duration_minutes": rng.choice([0, 61, "x"])}
            self.record("update_tournament", "PATCH", path, "admin", json={name: odd[name] for name in rng.sample(list(odd), rng.choice([1, 2, 6]))})

    def move_registration(self):
        rng = self.rng
        operation, suffix = rng.choice([("open_registration", "open-registration"), ("close_registration", "close-registration")])
        number = rng.choice([other for other in self.read_ids(m.Tournament) if other != self.main]) if rng.random() < 0.85 else rng.choice(ODD_PATH_IDS)
        self.record(operation, "POST", f"/tournaments/{number}/{suffix}", self.who_manages())

    def read_structure(self, tournament):
        structure = self.call_unrecorded("GET", f"/tournaments/{tournament}/category-structure")
        minimums = ("poomsae_min_gold", "poomsae_min_silver", "poomsae_min_bronze")
        return {
            "grade_groups": [{field: group[field] for field in ("id", "name", "from_grade", *minimums)} for group in structure["grade_groups"]],
            "age_divisions": [{field: division[field] for field in ("id", "name", "from_age", "weight_limits")} for division in structure["age_divisions"][1:]],
        }

    def change_structure(self, structure):
        rng = self.rng
        groups, divisions = structure["grade_groups"], structure["age_divisions"]
        grades = [grade.value for grade in m.Grade]
        change = rng.choice(["name", "limit", "limit", "limit", "no_limit", "group", "group", "no_group", "division", "division", "no_division", "minimums", "swap", "same"])
        limits = rng.choice(divisions)["weight_limits"][rng.choice(["male", "female"])]
        if change == "name":
            rng.choice(groups + divisions)["name"] = rng.choice(STRUCTURE_NAMES)
        elif change == "limit":
            limits.append(round(rng.uniform(20, 90), 1))
            limits.sort(key=float)
        elif change == "no_limit" and limits:
            limits.remove(rng.choice(limits))
        elif change == "group":
            free = [grade for grade in grades[1:] if grade not in [group["from_grade"] for group in groups]]
            groups.insert(-1, {"name": rng.choice(STRUCTURE_NAMES), "from_grade": rng.choice(free)})
            starts = sorted((grades.index(group["from_grade"]) for group in groups))
            for group, start in zip(groups, starts):
                group["from_grade"] = grades[start]
        elif change == "no_group" and len(groups) > 1:
            del groups[rng.randrange(len(groups) - 1)]
            groups[0]["from_grade"] = "kup_10"
        elif change == "division":
            divisions.append({"name": rng.choice(STRUCTURE_NAMES), "from_age": divisions[-1]["from_age"] + rng.randint(1, 9), "weight_limits": {"male": rng.choice([[], [50, "60.5"]]), "female": []}})
        elif change == "no_division" and len(divisions) > 1:
            del divisions[rng.randrange(len(divisions))]
            divisions[0]["from_age"] = 10
        elif change == "minimums":
            rng.choice(groups).update(poomsae_min_gold=rng.choice([None, 8.25]), poomsae_min_silver=rng.choice([None, 8.25, "7.1234"]), poomsae_min_bronze=rng.choice([None, 6]))
        elif change == "swap" and len(groups) > 2:
            groups[0], groups[1] = groups[1] | {"from_grade": groups[0]["from_grade"]}, groups[0] | {"from_grade": groups[1]["from_grade"]}

    def send_structure(self, tournament, structure, who="admin", query=""):
        self.record("update_category_structure", "PUT", f"/tournaments/{tournament}/category-structure{query}", who, json=structure)

    def replace_structure(self):
        rng = self.rng
        tournament = self.draft_tournament() if rng.random() < 0.9 else self.some_tournament()
        structure = self.read_structure(tournament)
        for _ in range(rng.choice([1, 1, 2, 3])):
            self.change_structure(structure)
        self.send_structure(tournament, structure, self.who_manages(), rng.choice(["", "", "", "?validate_only=true", "?validate_only=1", "?validate_only=no"]))

    def replace_structure_badly(self):
        rng = self.rng
        tournament = self.draft_tournament()
        structure = self.read_structure(tournament)
        groups, divisions = structure["grade_groups"], structure["age_divisions"]
        group, division = rng.choice(groups), rng.choice(divisions)
        mistake = rng.choice(["path", "broken_body", "query", "ids", "names", "order", "last_group", "nothing", "weights", "weights", "scores", "shapes", "shapes", "festival"])
        query = ""
        if mistake == "path":
            tournament = rng.choice(ODD_PATH_IDS)
        elif mistake == "broken_body":
            return self.record("update_category_structure", "PUT", f"/tournaments/{tournament}/category-structure", rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "query":
            query = f"?validate_only={rng.choice(['', 'si', '2'])}"
            group["name"] = rng.choice([None, "Bien"])
        elif mistake == "ids":
            rng.choice([group, division])["id"] = rng.choice([999, 1, groups[0]["id"], "x", 0])
        elif mistake == "names":
            rng.choice([group, division])["name"] = rng.choice(["", " ", f" {groups[0]['name']} ", divisions[-1]["name"], "z" * 61, None])
        elif mistake == "order":
            group["from_grade"] = rng.choice(["kup_10", "kup_9", "dan", "DAN"])
            division["from_age"] = rng.choice([9, 10, 11, 121, "x"])
        elif mistake == "last_group":
            groups.pop()
        elif mistake == "nothing":
            structure[rng.choice(list(structure))] = rng.choice([[], 5, None])
        elif mistake == "weights":
            division["weight_limits"][rng.choice(["male", "female"])] = rng.choice([[50, 50], [60, 50], list(range(1, 32)), rng.sample(ODD_WEIGHTS, 3), [rng.choice(ODD_WEIGHTS)], [rng.choice(ODD_WEIGHTS)], None])
        elif mistake == "scores":
            group["poomsae_min_gold"], group["poomsae_min_bronze"] = rng.choice(ODD_SCORES), rng.choice([9, *ODD_SCORES])
        elif mistake == "shapes":
            place = rng.choice([group, division])
            del place[rng.choice([field for field in place if not field.startswith(("id", "poomsae"))])]
        else:
            division["name"] = rng.choice(["Festival", " festival"])
        self.send_structure(tournament, structure, "admin", query)

    def use_every_operation_once(self):
        self.record("list_tournaments", "GET", "/tournaments", "admin")
        self.record("get_tournament", "GET", f"/tournaments/{self.main}")
        self.record("get_category_structure", "GET", f"/tournaments/{self.main}/category-structure")
        self.record("list_categories", "GET", f"/categories?tournament_id={self.main}")
        self.record("get_category", "GET", f"/categories/{self.categories[-1]}")
        self.record("list_category_registrants", "GET", f"/categories/{self.some_category()}/registrants", "admin")
        self.record("list_eligible_athletes", "GET", f"/categories/{self.rng.choice(self.categories)}/eligible-athletes", "admin")
        self.replace_structure()
        self.record("update_tournament", "PATCH", f"/tournaments/{self.draft}", "admin", json={"registration_deadline": self.future_deadline()})
        self.record("open_registration", "POST", f"/tournaments/{self.draft}/open-registration", "admin")

    def go_to_the_weigh_in(self):
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(milliseconds=self.rng.choice([-1, 0]))
        self.record("get_tournament", "GET", f"/tournaments/{self.main}")
        self.record("list_category_registrants", "GET", f"/categories/{self.some_category()}/registrants")
        self.record("list_categories", "GET", f"/categories?tournament_id={self.main}&has_registrants=true")
        self.record("close_registration", "POST", f"/tournaments/{self.open_tournament}/close-registration", "admin")

    def start_without_recording(self):
        FrozenClock.now += timedelta(days=2)
        self.call_unrecorded("POST", f"/tournaments/{self.main}/close-registration", accepted=(200, 409))
        self.call_unrecorded("POST", f"/tournaments/{self.main}/start")

    def play_some(self, count):
        reading = [self.read_tournament, self.read_tournament, self.list_categories, self.list_categories, self.read_category, self.read_category, self.read_category]
        writing = [self.update, self.update, self.update, self.update_badly, self.create_badly, self.move_registration, self.replace_structure, self.replace_structure, self.replace_structure_badly, self.replace_structure_badly]
        for action in self.rng.choices(reading + writing, k=count):
            FrozenClock.now += timedelta(minutes=self.rng.randint(1, 600), milliseconds=self.rng.randint(0, 999))
            action()

    def start_the_tournament(self):
        self.use_every_operation_once()
        self.play_some(8)
        self.create()
        self.play_some(self.rng.randint(12, 22))
        self.go_to_the_weigh_in()
        self.play_some(self.rng.randint(4, 8))
        self.start_without_recording()

    def play(self):
        self.play_some(self.rng.randint(8, 14))

    def close(self):
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        self.record("list_tournaments", "GET", "/tournaments")
        self.record("list_categories", "GET", f"/categories?tournament_id={self.main}")
        self.record("update_tournament", "PATCH", f"/tournaments/{self.main}", "admin", json=self.rng.choice([{"name": "Copa terminada"}, {"date": "2026-11-16"}, {"matches_start_at": None}, {"date": "2027-01-01"}]))
        self.record("get_tournament_ranking", "GET", f"/tournaments/{self.main}/ranking")


class PeopleGameRecorder(StructureGameRecorder):
    kind = "people-"

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"people-{seed}")

    def set_up(self):
        super().set_up()
        self.diamond = self.call_unrecorded("POST", "/tournaments", {"name": "Copa Diamante", "date": TOURNAMENT_DAY.isoformat(), "location": "El Alto"})["id"]
        self.call_unrecorded("PATCH", f"/tournaments/{self.diamond}", {"registration_deadline": "2026-10-20T00:00:00Z"})
        self.call_unrecorded("POST", f"/tournaments/{self.diamond}/open-registration")
        for athlete in self.rng.sample(self.read_ids(m.Athlete), 12) + self.read_ids(m.Athlete)[-10:]:
            self.register(athlete)

    def who_manages(self):
        return self.rng.choice(["admin"] * 8 + ["chief"] * 5 + [self.rng.choice(NOT_ALLOWED + ["table"])])

    def register(self, athlete):
        for tournament in self.rng.sample([self.main, self.open_tournament, self.diamond, self.diamond], 2):
            fitting = self.call_unrecorded("GET", f"/athletes/{athlete}/eligible-categories?tournament_id={tournament}")
            for category in self.rng.sample(fitting, min(len(fitting), self.rng.choice([1, 2, 2]))):
                self.call_unrecorded("POST", "/registrations", {"athlete_id": athlete, "category_id": category["id"]}, accepted=(201, 409))

    def register_someone(self):
        self.register(self.some_athlete())

    def weigh(self, registration):
        for weight, action in ((self.rng.choice([30, 40, 90.5]), "second-weigh-in"), (self.rng.choice([30, 40, 90.5]), None)):
            self.call_unrecorded("POST", f"/registrations/{registration}/weigh-in", {"weight_kg": weight}, accepted=(200, 201, 409))
            if action:
                self.call_unrecorded("POST", f"/registrations/{registration}/{action}", accepted=(200, 201, 409))

    def weigh_someone(self):
        registrations = self.read_ids(m.Registration)
        if registrations:
            self.weigh(self.rng.choice(registrations))

    def some_athlete(self):
        registered = sorted({athlete for athlete, in self.rows_of(m.Registration.athlete_id)})
        return self.rng.choice([self.rng.choice(registered or self.read_ids(m.Athlete)), self.rng.choice(self.read_ids(m.Athlete))])

    def some_club(self):
        return self.rng.choice(self.read_ids(m.Club))

    def retouched(self, name):
        plain = name.translate(str.maketrans("áéíóúñÁÉÍÓÚÑ", "aeiounAEIOUN"))
        return self.rng.choice([name, name.upper(), name.lower(), plain, name.replace(" ", "  "), f" {name} "])

    def new_ci(self):
        return self.rng.choice([str(8000000 + self.rng.randint(0, 9999)), f"{8000000 + self.rng.randint(0, 9999)}-1a", f" {80000 + self.rng.randint(0, 999)} "])

    def read_club(self):
        rng = self.rng
        if rng.random() < 0.4:
            return self.record("list_clubs", "GET", "/clubs", self.who_reads())
        self.record("get_club", "GET", f"/clubs/{self.some_club() if rng.random() < 0.7 else rng.choice(ODD_PATH_IDS)}", self.who_reads())

    def read_athlete(self):
        rng = self.rng
        self.record("get_athlete", "GET", f"/athletes/{self.some_athlete() if rng.random() < 0.8 else rng.choice(ODD_PATH_IDS)}", self.who_manages())

    def search(self):
        rng = self.rng
        name, ci = rng.choice(self.rows_of(m.Athlete.name, m.Athlete.ci))
        piece = name[rng.randint(0, 3):rng.randint(5, 9)]
        query = rng.choice([None, "", "  ", piece, piece, self.retouched(piece), self.retouched(piece), ci or "7000", "-1A", "-1a", "nadie", "70"])
        self.record("list_athletes", "GET", "/athletes" if query is None else f"/athletes?{urlencode({'q': query})}", self.who_manages())

    def see_where_an_athlete_fits(self):
        rng = self.rng
        athlete = self.some_athlete() if rng.random() < 0.9 else rng.choice(ODD_PATH_IDS)
        tournament = rng.choice([self.main, self.open_tournament, self.draft, self.diamond, self.diamond]) if rng.random() < 0.9 else rng.choice(ODD_QUERY_NUMBERS)
        query = f"?tournament_id={tournament}" if rng.random() < 0.95 else ""
        self.record("list_eligible_categories", "GET", f"/athletes/{athlete}/eligible-categories{query}", self.who_manages())

    def save_club(self):
        rng = self.rng
        saved = rng.choice([name for name, in self.rows_of(m.Club.name)])
        name = rng.choice([*CLUB_NAMES, *NEW_CLUB_NAMES, *NEW_CLUB_NAMES, *[self.retouched(saved)] * 6])
        if rng.random() < 0.5:
            return self.record("create_club", "POST", "/clubs", self.who_manages(), json={"name": name} | rng.choice([{}, {"id": 1}]))
        self.record("update_club", "PATCH", f"/clubs/{self.some_club()}", self.who_manages(), json=rng.choice([{"name": name}, {"name": name}, {"name": name}, {"name": None}, {}, {"id": 1}]))

    def save_club_badly(self):
        rng = self.rng
        operation, method, path = rng.choice([("create_club", "POST", "/clubs"), ("update_club", "PATCH", f"/clubs/{rng.choice([self.some_club(), rng.choice(ODD_PATH_IDS)])}")])
        if rng.random() < 0.3:
            return self.record(operation, method, path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        self.record(operation, method, path, "admin", json={"name": rng.choice([None, "", "   ", 5, [], "x" * 121, " " + "y" * 120, "z" * 120])})

    def ci_or_declaration(self):
        declared = [{"has_no_ci": True}, {"ci": None, "has_no_ci": True}, {"ci": "", "has_no_ci": True}, {"ci": "  ", "has_no_ci": "true"}]
        refused = [{}, {"ci": None}, {"ci": ""}, {"ci": " ", "has_no_ci": None}, {"has_no_ci": False}, {"ci": self.new_ci(), "has_no_ci": True}]
        with_ci = [{"ci": self.new_ci()}, {"ci": self.new_ci()}, {"ci": self.new_ci(), "has_no_ci": self.rng.choice([False, None, 0])}]
        return self.rng.choice(self.rng.choice([with_ci, with_ci, with_ci, declared, declared, refused]))

    def athlete_values(self):
        rng = self.rng
        return {
            "name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}", **self.ci_or_declaration(),
            "birth_date": f"{TOURNAMENT_DAY.year - rng.choice([6, 9, 10, 11, 12, 14, 15, 17, 18, 29, 30, 50])}-{rng.choice(['01-01', '12-31', '06-01'])}",
            "gender": rng.choice(["male", "female"]), "grade": rng.choice([grade.value for grade in m.Grade]), "weight_kg": rng.choice([20.5, 26, 26.1, 37, 40, "40.1", 48.1, 55, 80, 80.1, rng.choice([0.1, 300])]),
            "height_cm": rng.choice([None, 50, 152, "163", 250]), "club_id": self.some_club(),
        }

    def odd_athlete_values(self):
        rng = self.rng
        return {
            "name": rng.choice([None, "", "  ", 5, "x" * 121]), "ci": rng.choice([5, "1234", "1234567890", "12345-1", "12345 1A", "1234567-1AB", "CI 1234567", [], True]), "has_no_ci": rng.choice([2, "si", "", [], 1.5, True]),
            "birth_date": rng.choice([None, *ODD_DAYS]), "gender": rng.choice([None, "MALE", "otro", 1]), "grade": rng.choice([None, "KUP_1", "kup_11", 3]), "weight_kg": rng.choice(ODD_PERSON_WEIGHTS),
            "height_cm": rng.choice([49, 251, "x", 1.5, []]), "club_id": rng.choice([0, *ODD_NUMBERS]),
        }

    def create_athlete(self):
        rng = self.rng
        body = self.athlete_values()
        if rng.random() < 0.5:
            known = self.rows_of(m.Athlete.name, m.Athlete.birth_date, m.Athlete.ci)
            name, birth_date, _ = rng.choice(rng.choice([known, [athlete for athlete in known if athlete.ci]]) or known)
            body |= {"name": self.retouched(name), "birth_date": birth_date.isoformat()}
        if rng.random() < 0.3:
            del body["height_cm"]
        self.record("create_athlete", "POST", "/athletes", self.who_manages(), json=body | rng.choice([{}, {}, {"account_id": 1, "id": 1}]))

    def create_athlete_badly(self):
        rng = self.rng
        body = self.athlete_values()
        mistake = rng.choice(["ci", "ci", "club", "broken_body", "missing_field", "fields", "fields", "fields"])
        if mistake == "broken_body":
            return self.record("create_athlete", "POST", "/athletes", rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        if mistake == "ci":
            taken = [ci for ci, in self.rows_of(m.Athlete.ci) if ci]
            body |= {"ci": rng.choice([ci.lower() for ci in taken] + [f" {ci} " for ci in taken] or ["7000000"]), "has_no_ci": False, "club_id": rng.choice([body["club_id"], body["club_id"], 999])}
        elif mistake == "club":
            body["club_id"] = 999
        elif mistake == "missing_field":
            body = {name: value for name, value in body.items() if rng.random() < 0.6}
        else:
            odd = self.odd_athlete_values()
            body |= {name: odd[name] for name in rng.sample(list(odd), rng.choice([1, 1, 2, 3, 8]))}
        self.record("create_athlete", "POST", "/athletes", "admin", json=body)

    def update_athlete(self):
        rng = self.rng
        values = self.athlete_values()
        names = rng.sample(["name", "ci", "height_cm", "club_id", "gender", "grade", "grade", "birth_date", "birth_date", "weight_kg", "weight_kg", "weight_kg"], rng.choice([0, 1, 1, 2, 2, 3]))
        body = {name: rng.choice([values[name]] * 8 + [None]) for name in names if name != "ci"}
        athlete = self.some_athlete()
        if "ci" in names:
            body |= {name: values[name] for name in ("ci", "has_no_ci") if name in values}
        if "ci" in names and rng.random() < 0.4:
            body["ci"] = next(ci for number, ci in self.rows_of(m.Athlete.id, m.Athlete.ci) if number == athlete)
        if rng.random() < 0.2:
            body |= {"id": 1, "account_id": 1}
        query = rng.choice(["", "", "?confirm_withdrawal=true", "?confirm_withdrawal=1", "?confirm_withdrawal=no"])
        who = self.who_manages()
        response = self.record("update_athlete", "PATCH", f"/athletes/{athlete}{query}", who, json=body)
        if response.status_code == 409 and "Hay que confirmar" in response.text and rng.random() < 0.8:
            self.record("update_athlete", "PATCH", f"/athletes/{athlete}?confirm_withdrawal=yes", who, json=body)

    def update_athlete_badly(self):
        rng = self.rng
        path = f"/athletes/{self.some_athlete()}"
        odd = self.odd_athlete_values()
        mistake = rng.choice(["path", "broken_body", "query", "ci", "club", "fields", "fields", "fields"])
        if mistake == "path":
            self.record("update_athlete", "PATCH", f"/athletes/{rng.choice(ODD_PATH_IDS)}", "admin", json=rng.choice([{}, {"club_id": 999}, {"name": ""}]))
        elif mistake == "broken_body":
            self.record("update_athlete", "PATCH", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "query":
            self.record("update_athlete", "PATCH", f"{path}?confirm_withdrawal={rng.choice(['', 'si', '2'])}", "admin", json=rng.choice([{}, {"grade": "otro"}]))
        elif mistake == "ci":
            taken = [ci for ci, in self.rows_of(m.Athlete.ci) if ci]
            self.record("update_athlete", "PATCH", path, "admin", json={"ci": rng.choice(taken or ["7000000"]).lower(), "weight_kg": rng.choice([200, 40])})
        elif mistake == "club":
            self.record("update_athlete", "PATCH", path, "admin", json={"club_id": 999, "ci": "7000000"})
        else:
            self.record("update_athlete", "PATCH", path, "admin", json={name: odd[name] for name in rng.sample(list(odd), rng.choice([1, 1, 2, 3, 8]))})

    def first_registered(self):
        return min(athlete for athlete, in self.rows_of(m.Registration.athlete_id))

    def take_someone_out_of_a_category(self):
        athlete = self.first_registered()
        body = self.rng.choice([{"weight_kg": 26}, {"weight_kg": 90}, {"grade": "dan"}, {"birth_date": "2017-01-01"}, {"birth_date": "1990-12-31"}, {"gender": "female", "weight_kg": 56.1}, {"gender": "male"}])
        for query in ("", "?confirm_withdrawal=true"):
            self.record("update_athlete", "PATCH", f"/athletes/{athlete}{query}", "admin", json=body)

    def use_every_operation_once(self):
        self.record("list_clubs", "GET", "/clubs")
        self.record("get_club", "GET", f"/clubs/{self.some_club()}")
        self.record("create_club", "POST", "/clubs", "admin", json={"name": "Escuela Illimani"})
        self.record("update_club", "PATCH", f"/clubs/{self.some_club()}", "admin", json={"name": "Escuela Sajama"})
        self.record("list_athletes", "GET", "/athletes", "admin")
        self.record("get_athlete", "GET", f"/athletes/{self.some_athlete()}", "admin")
        self.record("list_eligible_categories", "GET", f"/athletes/{self.some_athlete()}/eligible-categories?tournament_id={self.diamond}", "admin")
        self.create_athlete()
        self.take_someone_out_of_a_category()

    def go_to_the_weigh_in(self):
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(milliseconds=self.rng.choice([-1, 0, 0]))
        for registration in self.read_ids(m.Registration, athlete_id=self.first_registered()):
            self.weigh(registration)
        self.take_someone_out_of_a_category()

    def play_some(self, count):
        reading = [self.read_club, self.read_club, self.read_athlete, self.search, self.search, self.see_where_an_athlete_fits, self.see_where_an_athlete_fits]
        writing = [self.save_club, self.save_club, self.save_club_badly, self.create_athlete, self.create_athlete, self.create_athlete_badly, self.create_athlete_badly, self.update_athlete_badly, self.update_athlete_badly]
        for action in self.rng.choices(reading + writing + [self.update_athlete] * 6 + [self.register_someone, self.weigh_someone], k=count):
            FrozenClock.now += timedelta(minutes=self.rng.randint(1, 600), milliseconds=self.rng.randint(0, 999))
            action()

    def start_the_tournament(self):
        self.use_every_operation_once()
        self.play_some(self.rng.randint(20, 30))
        self.go_to_the_weigh_in()
        self.play_some(self.rng.randint(8, 12))
        self.start_without_recording()

    def play(self):
        self.play_some(self.rng.randint(10, 16))

    def close(self):
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        self.play_some(4)
        self.record("list_athletes", "GET", "/athletes", "admin")
        self.record("get_tournament_ranking", "GET", f"/tournaments/{self.main}/ranking")


class RegistrationGameRecorder(PeopleGameRecorder):
    kind = "registration-"

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"registration-{seed}")

    def who_weighs(self):
        return self.rng.choice(["weigher"] * 9 + ["admin"] * 3 + ["chief", self.rng.choice([None, "inspector", "table", "inactive_table", "expired", "garbage"])])

    def read_registrations(self):
        with self.sessions() as session:
            return [
                {"id": r.id, "athlete": r.athlete_id, "category": r.category_id, "tournament": r.tournament_id, "status": r.weigh_in_status.name, "tournament_status": r.category.tournament.status,
                 "min_weight": r.category.min_weight, "max_weight": r.category.max_weight}
                for r in session.query(m.Registration).order_by(m.Registration.id)
            ]

    def some_registration(self, *statuses):
        found = self.read_registrations()
        wanted = [r for r in found if r["tournament_status"] == m.TournamentStatus.WEIGH_IN and (not statuses or r["status"] in statuses)]
        return self.rng.choice(wanted if wanted and self.rng.random() < 0.85 else found)

    def fitting_categories(self, athlete, tournament):
        return [category["id"] for category in self.call_unrecorded("GET", f"/athletes/{athlete}/eligible-categories?tournament_id={tournament}")]

    def enroll(self):
        rng = self.rng
        athlete = self.some_athlete()
        fitting = self.fitting_categories(athlete, rng.choice([self.main, self.open_tournament, self.diamond, self.diamond, self.draft]))
        category = rng.choice(fitting) if fitting and rng.random() < 0.7 else self.some_category()
        self.record("create_registration", "POST", "/registrations", self.who_manages(), json={"athlete_id": athlete, "category_id": category} | rng.choice([{}, {}, {"weigh_in_status": "cleared", "id": 1}]))

    def enroll_almost_fitting(self):
        rng = self.rng
        athlete = self.some_athlete()
        with self.sessions() as session:
            gender = session.get(m.Athlete, athlete).gender
            same_gender = [category.id for category in session.query(m.Category).filter_by(gender=gender, tournament_id=rng.choice([self.main, self.diamond])).order_by(m.Category.id)]
        self.record("create_registration", "POST", "/registrations", "admin", json={"athlete_id": athlete, "category_id": rng.choice(same_gender)})

    def enroll_again(self):
        registration = self.some_registration()
        same_tournament = self.fitting_categories(registration["athlete"], registration["tournament"])
        category = self.rng.choice([registration["category"], *same_tournament])
        self.record("create_registration", "POST", "/registrations", "admin", json={"athlete_id": registration["athlete"], "category_id": category})

    def enroll_badly(self):
        rng = self.rng
        body = {"athlete_id": self.some_athlete(), "category_id": self.some_category()}
        mistake = rng.choice(["broken_body", "missing_field", "unknown", "unknown", "fields", "fields"])
        if mistake == "broken_body":
            return self.record("create_registration", "POST", "/registrations", rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        if mistake == "missing_field":
            del body[rng.choice(list(body))]
        elif mistake == "unknown":
            body |= rng.choice([{"athlete_id": 999999}, {"category_id": 999999}, {"athlete_id": 999999, "category_id": 999999}])
        else:
            body |= {name: rng.choice([0, *ODD_NUMBERS]) for name in rng.sample(list(body), rng.choice([1, 2]))}
        self.record("create_registration", "POST", "/registrations", "admin", json=body)

    def list_registrations(self):
        rng = self.rng
        filters = {}
        if rng.random() < 0.6:
            filters["tournament_id"] = rng.choice([self.main, self.open_tournament, self.diamond, self.draft, 999999])
        if rng.random() < 0.5:
            filters["category_id"] = self.some_category()
        if rng.random() < 0.15:
            filters[rng.choice(["tournament_id", "category_id"])] = rng.choice(ODD_QUERY_NUMBERS)
        self.record("list_registrations", "GET", f"/registrations?{urlencode(filters)}" if filters else "/registrations", self.who_weighs())

    def change_category(self):
        rng = self.rng
        registration = self.some_registration()
        fitting = self.fitting_categories(registration["athlete"], registration["tournament"])
        category = rng.choice([registration["category"], *fitting, *fitting, self.some_category(), rng.choice(self.read_ids(m.Category, tournament_id=registration["tournament"]))])
        self.record("update_registration_category", "PATCH", f"/registrations/{registration['id']}", self.who_manages(), json={"category_id": category})

    def correct_a_wrong_category(self):
        registration = self.rng.choice([r for r in self.read_registrations() if r["tournament_status"] in (m.TournamentStatus.REGISTRATION_OPEN, m.TournamentStatus.WEIGH_IN)])
        with self.sessions() as session:
            category = session.get(m.Category, registration["category"])
            others = [other.id for other in session.query(m.Category).filter_by(tournament_id=registration["tournament"], discipline=category.discipline).order_by(m.Category.id) if other.id != category.id]
            taken = {category for category, in session.query(m.Registration.category_id).filter_by(athlete_id=registration["athlete"])}
            session.get(m.Registration, registration["id"]).category_id = self.rng.choice([other for other in others if other not in taken])
            session.commit()
        fitting = self.fitting_categories(registration["athlete"], registration["tournament"])
        for category in self.rng.sample(fitting, len(fitting)):
            self.record("update_registration_category", "PATCH", f"/registrations/{registration['id']}", self.rng.choice(["admin", "chief"]), json={"category_id": category})

    def change_category_badly(self):
        rng = self.rng
        path = f"/registrations/{self.some_registration()['id']}"
        mistake = rng.choice(["path", "path", "broken_body", "unknown", "field", "field"])
        if mistake == "path":
            self.record("update_registration_category", "PATCH", f"/registrations/{rng.choice(ODD_PATH_IDS)}", "admin", json=rng.choice([{}, {"category_id": 1}, {"category_id": "x"}]))
        elif mistake == "broken_body":
            self.record("update_registration_category", "PATCH", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        else:
            self.record("update_registration_category", "PATCH", path, "admin", json={"category_id": 999999 if mistake == "unknown" else rng.choice([0, *ODD_NUMBERS])})

    def withdraw(self):
        rng = self.rng
        number = rng.choice(self.read_registrations())["id"] if rng.random() < 0.8 else rng.choice(ODD_PATH_IDS)
        self.record("delete_registration", "DELETE", f"/registrations/{number}", self.who_manages())

    def weight_near_the_limits(self, registration):
        limits = [limit for limit in (registration["min_weight"], registration["max_weight"]) if limit is not None]
        near = [round(limit + change, 1) for limit in limits for change in (-0.1, 0, 0, 0.1)]
        return self.rng.choice([*near, *near, 40, "40.1", 95.5])

    def record_weight(self):
        registration = self.some_registration("PENDING", "SECOND_ALLOWED")
        self.record("record_weigh_in", "POST", f"/registrations/{registration['id']}/weigh-in", self.who_weighs(), json={"weight_kg": self.weight_near_the_limits(registration)} | self.rng.choice([{}, {}, {"weigh_in_status": "cleared"}]))

    def record_weight_badly(self):
        rng = self.rng
        path = f"/registrations/{self.some_registration()['id']}/weigh-in"
        mistake = rng.choice(["path", "broken_body", "any_status", "any_status", "field", "field"])
        if mistake == "path":
            self.record("record_weigh_in", "POST", f"/registrations/{rng.choice(ODD_PATH_IDS)}/weigh-in", "weigher", json=rng.choice([{}, {"weight_kg": 40}, {"weight_kg": 0}]))
        elif mistake == "broken_body":
            self.record("record_weigh_in", "POST", path, rng.choice(["weigher", None]), raw_body=rng.choice(BROKEN_BODIES))
        else:
            self.record("record_weigh_in", "POST", path, "weigher", json={"weight_kg": 40 if mistake == "any_status" else rng.choice([*ODD_PERSON_WEIGHTS, 0.1, 300, True])})

    def decide(self):
        rng = self.rng
        operation, action = rng.choice([("allow_second_weigh_in", "second-weigh-in"), ("disqualify_for_weight", "disqualify")])
        number = self.some_registration(*rng.choice([["FAILED_FIRST"], ["FAILED_FIRST"], []]))["id"] if rng.random() < 0.92 else rng.choice(ODD_PATH_IDS)
        self.record(operation, "POST", f"/registrations/{number}/{action}", self.who_weighs())

    def clear_weight(self):
        rng = self.rng
        number = self.some_registration(*rng.choice([["CLEARED", "FAILED_FIRST", "SECOND_ALLOWED", "DISQUALIFIED"], []]))["id"] if rng.random() < 0.92 else rng.choice(ODD_PATH_IDS)
        self.record("clear_weigh_in", "DELETE", f"/registrations/{number}/weigh-in", self.who_weighs())

    def fail_and_weigh_again(self):
        registration = self.some_registration("PENDING")
        path = f"/registrations/{registration['id']}"
        self.record("record_weigh_in", "POST", f"{path}/weigh-in", "weigher", json={"weight_kg": 150})
        operation, action = self.rng.choice([("allow_second_weigh_in", "second-weigh-in")] * 3 + [("disqualify_for_weight", "disqualify")])
        self.record(operation, "POST", f"{path}/{action}", "weigher")
        self.record("record_weigh_in", "POST", f"{path}/weigh-in", "weigher", json={"weight_kg": self.weight_near_the_limits(registration)})

    def use_every_operation_once(self):
        self.enroll()
        self.correct_a_wrong_category()
        self.record("list_registrations", "GET", f"/registrations?tournament_id={self.main}", "weigher")
        self.withdraw()

    def go_to_the_weigh_in(self):
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(milliseconds=self.rng.choice([-1, 0, 0]))
        self.fail_and_weigh_again()
        self.clear_weight()
        self.decide()

    def play_some(self, count, weighing=False):
        enrolling = [self.enroll, self.enroll, self.enroll_almost_fitting, self.enroll_again, self.enroll_badly, self.change_category, self.change_category, self.correct_a_wrong_category, self.change_category_badly, self.withdraw, self.list_registrations, self.list_registrations]
        weigh_ins = [self.record_weight, self.record_weight, self.record_weight, self.record_weight_badly, self.decide, self.decide, self.clear_weight, self.fail_and_weigh_again]
        for action in self.rng.choices(enrolling + weigh_ins * 3 if weighing else enrolling * 2 + weigh_ins, k=count):
            FrozenClock.now += timedelta(minutes=self.rng.randint(1, 60), milliseconds=self.rng.randint(0, 999))
            action()

    def start_the_tournament(self):
        self.use_every_operation_once()
        self.play_some(self.rng.randint(12, 18))
        self.go_to_the_weigh_in()
        self.play_some(self.rng.randint(18, 26), weighing=True)
        self.start_without_recording()

    def play(self):
        self.play_some(self.rng.randint(5, 8))
        FrozenClock.now = datetime(2026, 10, 20, tzinfo=timezone.utc)
        self.play_some(self.rng.randint(8, 14), weighing=True)

    def close(self):
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        self.play_some(4)
        self.record("list_registrations", "GET", "/registrations", "admin")
        self.record("get_tournament_ranking", "GET", f"/tournaments/{self.main}/ranking")


class AreaGameRecorder(StructureGameRecorder):
    kind = "area-"

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"area-{seed}")

    def set_up(self):
        super().set_up()
        rng = self.rng
        with self.sessions() as session:
            session.get(m.Tournament, self.main).match_duration_minutes = rng.choice([10, 7, 1, 60])
            session.commit()
        if rng.random() < 0.85:
            self.call_unrecorded("PATCH", f"/tournaments/{self.main}", {"matches_start_at": rng.choice(["2026-10-03T09:00:00-04:00", "2026-10-01T10:30:15.250000Z", "2026-10-03T23:58:00Z"])})

    def who_manages(self):
        return self.rng.choice(["admin"] * 9 + ["chief"] * 6 + [self.rng.choice(NOT_ALLOWED + ["table"])])

    def areas_of(self, tournament):
        return self.read_ids(m.Area, tournament_id=tournament)

    def some_area(self):
        return self.rng.choice(self.areas_of(self.main) * 4 + self.read_ids(m.Area))

    def some_tournament(self):
        return self.rng.choice([self.main] * 5 + [self.draft, self.open_tournament])

    def matches_in_queue(self, area):
        with self.sessions() as session:
            return [
                {"id": match.id, "waits": match.status == m.MatchStatus.PENDING and not match.round_scores}
                for match in session.query(m.Match).filter_by(area_id=area).order_by(m.Match.queue_position, m.Match.id)
            ]

    def list_areas(self):
        tournament = self.some_tournament() if self.rng.random() < 0.85 else self.rng.choice(ODD_PATH_IDS)
        self.record("list_areas", "GET", f"/tournaments/{tournament}/areas", self.who_reads())

    def create_area(self):
        rng = self.rng
        body = {"name": rng.choice(AREA_NAMES), "color": rng.choice(AREA_COLORS)} | rng.choice([{}, {}, {"id": 1, "tournament_id": 1}])
        self.record("create_area", "POST", f"/tournaments/{self.some_tournament()}/areas", self.who_manages(), json=body)

    def update_area(self):
        rng = self.rng
        values = {"name": rng.choice([*AREA_NAMES, None]), "color": rng.choice([*AREA_COLORS, None])}
        body = {name: values[name] for name in rng.sample(list(values), rng.choice([0, 1, 1, 1, 2]))}
        self.record("update_area", "PATCH", f"/areas/{self.some_area()}", self.who_manages(), json=body)

    def save_area_badly(self):
        rng = self.rng
        operation, method, path = rng.choice([
            ("create_area", "POST", f"/tournaments/{rng.choice([self.main, rng.choice(ODD_PATH_IDS)])}/areas"),
            ("update_area", "PATCH", f"/areas/{rng.choice([self.some_area(), rng.choice(ODD_PATH_IDS)])}"),
        ])
        if rng.random() < 0.2:
            return self.record(operation, method, path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        odd = {"name": rng.choice([None, "", "   ", 5, [], "x" * 61, " " + "y" * 60]), "color": rng.choice(ODD_AREA_COLORS)}
        self.record(operation, method, path, "admin", json={name: odd[name] for name in rng.sample(list(odd), rng.choice([1, 2, 2]))})

    def delete_area(self):
        rng = self.rng
        self.record("delete_area", "DELETE", f"/areas/{self.some_area() if rng.random() < 0.9 else rng.choice(ODD_PATH_IDS)}", self.who_manages())

    def delete_an_area_that_can_be_deleted(self):
        with self.sessions() as session:
            fighting = {match.area_id for match in session.query(m.Match).filter_by(status=m.MatchStatus.PENDING) if match.round_scores}
        free = [area for area in self.areas_of(self.main) if area not in fighting]
        if free and len(self.areas_of(self.main)) > 1:
            self.record("delete_area", "DELETE", f"/areas/{self.rng.choice(free)}", "admin")

    def assign_areas(self):
        rng = self.rng
        tournament = self.some_tournament()
        area = rng.choice([*self.areas_of(tournament) * 3, None])
        categories = self.read_ids(m.Category, tournament_id=tournament)
        filters = {"age_division_id": rng.choice(self.read_ids(m.AgeDivision, tournament_id=tournament)), "gender": rng.choice(["male", "female"]), "discipline": rng.choice(["sparring", "poomsae"])}
        by_ids = {"category_ids": rng.choices(categories, k=rng.randint(1, 4))} | rng.choice([{}, {}, {"gender": None, "discipline": None}])
        by_filters = {name: filters[name] for name in rng.sample(list(filters), rng.choice([1, 1, 2, 3]))} | rng.choice([{}, {}, {"category_ids": []}, {"category_ids": None}])
        self.record("assign_areas_to_categories", "PUT", f"/tournaments/{tournament}/category-areas", self.who_manages(), json={"area_id": area} | rng.choice([by_ids, by_ids, by_filters]))

    def assign_areas_badly(self):
        rng = self.rng
        path = f"/tournaments/{self.main}/category-areas"
        area = rng.choice(self.areas_of(self.main))
        category = rng.choice(self.categories)
        foreign_division = rng.choice(self.read_ids(m.AgeDivision, tournament_id=self.draft))
        mistake = rng.choice(["path", "broken_body", "fields", "fields", "fields", "rule", "rule", "rule", "rule"])
        if mistake == "path":
            self.record("assign_areas_to_categories", "PUT", f"/tournaments/{rng.choice(ODD_PATH_IDS)}/category-areas", "admin", json={"area_id": rng.choice([area, 0]), "category_ids": [category]})
        elif mistake == "broken_body":
            self.record("assign_areas_to_categories", "PUT", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "fields":
            odd = {"area_id": rng.choice([0, *ODD_NUMBERS]), "category_ids": rng.choice([5, "1", [category, rng.choice([0, *ODD_NUMBERS])]]), "age_division_id": rng.choice([0, *ODD_NUMBERS]), "gender": rng.choice(["MALE", "", 1]), "discipline": rng.choice(["otra", 1])}
            self.record("assign_areas_to_categories", "PUT", path, "admin", json={name: odd[name] for name in rng.sample(list(odd), rng.choice([1, 2, 5]))})
        else:
            self.record("assign_areas_to_categories", "PUT", path, "admin", json=rng.choice([
                {"area_id": area}, {"area_id": area, "category_ids": []}, {"area_id": area, "category_ids": [category], "gender": "male"}, {"area_id": 999999, "category_ids": [category]}, {"area_id": 999999},
                {"area_id": rng.choice(self.areas_of(self.draft) or [999999]), "category_ids": [category]}, {"area_id": area, "category_ids": [category, 999999]}, {"area_id": area, "category_ids": [category, self.draft_category]},
                {"area_id": area, "age_division_id": 999999}, {"area_id": None, "age_division_id": foreign_division, "gender": "male"},
            ]))

    def see_queue(self):
        rng = self.rng
        self.record("get_area_queue", "GET", f"/areas/{self.some_area() if rng.random() < 0.9 else rng.choice(ODD_PATH_IDS)}/queue", self.who_reads())

    def busy_area(self):
        areas = self.areas_of(self.main)
        return self.rng.choice([area for area in areas if any(match["waits"] for match in self.matches_in_queue(area))] or areas)

    def reorder_queue(self):
        area = self.busy_area()
        waiting = [match["id"] for match in self.matches_in_queue(area) if match["waits"]]
        self.rng.shuffle(waiting)
        self.record("reorder_area_queue", "PUT", f"/areas/{area}/queue", self.who_manages(), json={"match_ids": waiting})

    def reorder_queue_badly(self):
        rng = self.rng
        area = self.busy_area()
        queue = self.matches_in_queue(area)
        waiting = [match["id"] for match in queue if match["waits"]]
        others = [match["id"] for match in self.read_matches() if match["id"] not in waiting]
        mistake = rng.choice(["path", "broken_body", "missing_one", "one_more", "one_more", "repeated", "odd_one", "not_a_list"])
        path = f"/areas/{area}/queue"
        if mistake == "path":
            path = f"/areas/{rng.choice([*ODD_PATH_IDS, *self.areas_of(self.draft)])}/queue"
        elif mistake == "broken_body":
            return self.record("reorder_area_queue", "PUT", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        elif mistake == "missing_one":
            waiting = waiting[1:]
        elif mistake == "one_more":
            waiting.append(rng.choice(others or [999999]))
        elif mistake == "repeated":
            waiting += waiting[:1] or [1, 1]
        elif mistake == "odd_one":
            waiting.insert(0, rng.choice([0, *ODD_NUMBERS]))
        self.record("reorder_area_queue", "PUT", path, "admin", json={"match_ids": rng.choice([None, 5, "1"]) if mistake == "not_a_list" else waiting})

    def move_match(self):
        waiting = [match["id"] for area in self.areas_of(self.main) for match in self.matches_in_queue(area) if match["waits"]]
        if waiting:
            self.record("move_match_to_area", "POST", f"/matches/{self.rng.choice(waiting)}/move", self.who_manages(), json={"area_id": self.rng.choice(self.areas_of(self.main))})

    def move_match_badly(self):
        rng = self.rng
        match = rng.choice(self.read_matches())["id"]
        area = rng.choice(self.areas_of(self.main))
        mistake = rng.choice(["path", "broken_body", "any_match", "any_match", "any_match", "area", "area", "field"])
        if mistake == "path":
            self.record("move_match_to_area", "POST", f"/matches/{rng.choice(ODD_PATH_IDS)}/move", "admin", json=rng.choice([{"area_id": area}, {"area_id": 999999}, {}]))
        elif mistake == "broken_body":
            self.record("move_match_to_area", "POST", f"/matches/{match}/move", rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        else:
            area = {"any_match": area, "area": rng.choice([999999, *self.areas_of(self.draft)]), "field": rng.choice([0, *ODD_NUMBERS])}[mistake]
            self.record("move_match_to_area", "POST", f"/matches/{match}/move", "admin", json={"area_id": area})

    def play_a_match(self):
        rng = self.rng
        matches = self.read_matches()
        ready = [match for match in matches if match["ready"]]
        started = [match for match in ready if match["rounds"]]
        withdrawn = [match for match in matches if match["forfeited"]]
        if withdrawn and rng.random() < 0.1:
            self.undo_forfeit(rng.choice(withdrawn))
        elif ready:
            match = rng.choice(started if started and rng.random() < 0.7 else ready)
            self.forfeit(match) if rng.random() < 0.15 else self.record_round(match)

    def happen_unrecorded(self):
        self.unrecorded_event(self.read_matches())

    def use_every_operation_once(self):
        self.record("list_areas", "GET", f"/tournaments/{self.main}/areas")
        self.record("create_area", "POST", f"/tournaments/{self.main}/areas", "admin", json={"name": "Tatami sur", "color": "#8E24AA"})
        self.record("update_area", "PATCH", f"/areas/{self.areas_of(self.main)[-1]}", "admin", json={"name": "Tatami norte"})
        self.assign_areas()
        self.see_queue()

    def play_some(self, count, actions):
        for action in self.rng.choices(actions, k=count):
            FrozenClock.now += timedelta(minutes=self.rng.randint(0, 12), seconds=self.rng.randint(1, 59), milliseconds=self.rng.randint(0, 999))
            action()

    def of_areas(self):
        return [self.list_areas, self.create_area, self.create_area, self.update_area, self.update_area, self.save_area_badly, self.delete_area, self.delete_area, self.assign_areas, self.assign_areas, self.assign_areas, self.assign_areas_badly]

    def of_queues(self):
        return [self.see_queue, self.see_queue, self.see_queue, self.reorder_queue, self.reorder_queue, self.reorder_queue_badly, self.move_match, self.move_match, self.move_match, self.move_match_badly]

    def start_the_tournament(self):
        self.use_every_operation_once()
        self.play_some(self.rng.randint(10, 16), [*self.of_areas(), self.see_queue])
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc)
        self.start_without_recording()

    def play(self):
        if not self.read_matches():
            return
        fighting = [self.play_a_match] * 12 + [self.happen_unrecorded] * 3
        self.reorder_queue()
        self.move_match()
        self.play_some(self.rng.randint(20, 30), self.of_queues() + fighting)
        self.delete_an_area_that_can_be_deleted()
        self.play_some(self.rng.randint(20, 30), self.of_queues() + self.of_areas() + fighting)
        for area in self.areas_of(self.main):
            self.record("get_area_queue", "GET", f"/areas/{area}/queue")

    def close(self):
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        if self.read_matches():
            self.play_some(3, self.of_queues())
        self.play_some(3, self.of_areas())
        self.record("list_areas", "GET", f"/tournaments/{self.main}/areas")
        self.record("list_categories", "GET", f"/categories?tournament_id={self.main}")


class LiveGameRecorder(AreaGameRecorder):
    kind = "live-"

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"live-{seed}")
        self.watched_tournament = self.last_board = None
        live_stream.STREAM_MAX_SECONDS = 0

    def read_board(self):
        with self.sessions() as session:
            return live_board.build_board(session, self.watched_tournament)

    def record(self, operation, method, path, who=None, **body):
        live_board._history.clear()
        response = super().record(operation, method, path, who, **body)
        step = self.steps[-1]
        if self.watched_tournament and ("before" in step or "changes" in step):
            board = self.read_board()
            events = [{"event": event.name, "data": json.loads(event.data)} for event in live_board.board_events(self.last_board, board)]
            self.last_board = board
            if events:
                step["events"] = events
        return response

    def watch(self, tournament=None):
        tournament = tournament or self.rng.choice([self.main] * 5 + [self.open_tournament])
        self.watched_tournament = None
        if self.record("stream_live_board", "GET", f"/tournaments/{tournament}/live/stream", self.rng.choice([None, None, "table", "admin"])).status_code == 200:
            self.watched_tournament = tournament
            self.last_board = self.read_board()

    def fail_to_watch(self):
        tournament, who = self.rng.choice([(self.draft, None), (self.draft, "inspector"), (999999, None), (self.main, "expired"), (self.main, "garbage")])
        self.record("stream_live_board", "GET", f"/tournaments/{tournament}/live/stream", who)

    def see_board(self):
        tournament = self.some_tournament() if self.rng.random() < 0.9 else self.rng.choice(ODD_PATH_IDS)
        self.record("get_live_board", "GET", f"/tournaments/{tournament}/live", self.who_reads())

    def see_match(self):
        rng = self.rng
        match = rng.choice([match["id"] for match in self.read_matches()] or [1]) if rng.random() < 0.9 else rng.choice(ODD_PATH_IDS)
        self.record("get_match", "GET", f"/matches/{match}", rng.choice([None, None, None, "table", "garbage"]))

    def see_matches_of(self, operation, place, model):
        rng = self.rng
        number = rng.choice(self.read_ids(model)) if rng.random() < 0.93 else rng.choice(ODD_PATH_IDS)
        tournament = rng.choice([self.main] * 9 + [self.some_tournament(), rng.choice(ODD_PATH_IDS)])
        self.record(operation, "GET", f"/tournaments/{tournament}/{place}/{number}/matches", self.who_reads())

    def see_matches_of_a_fighter(self):
        fighters = [side for match in self.read_matches() for side in (match["red"], match["blue"]) if side]
        if fighters:
            self.record("list_athlete_matches", "GET", f"/tournaments/{self.main}/athletes/{self.rng.choice(fighters)}/matches")

    def see_athlete_matches(self):
        self.see_matches_of("list_athlete_matches", "athletes", m.Athlete)

    def see_club_matches(self):
        self.see_matches_of("list_club_matches", "clubs", m.Club)

    def who_has(self, role):
        return self.rng.choice([role] * 6 + ["admin"] * 3 + ["chief"] * 2 + [self.rng.choice([*NOT_ALLOWED, "table"])])

    def some_match(self, *phases):
        matches = self.read_matches()
        wanted = [match for match in matches if match["ready"] and not match["rounds"] and match["phase"] in phases]
        return self.rng.choice(wanted if wanted and self.rng.random() < 0.85 else matches or [{"id": 1}])["id"]

    def call_match(self):
        self.record("call_match_to_inspection", "POST", f"/matches/{self.some_match('PENDING')}/call", self.who_has("table"))

    def undo_call(self):
        self.record("undo_match_call", "DELETE", f"/matches/{self.some_match('CALLED', 'READY')}/call", self.who_has("table"))

    def inspect(self):
        rng = self.rng
        sides = {side: rng.choice([True, True, True, False, None]) for side in rng.sample(["red_inspected", "blue_inspected"], rng.choice([0, 1, 1, 2, 2, 2]))}
        self.record("set_match_inspection", "PUT", f"/matches/{self.some_match('CALLED', 'READY')}/inspection", self.who_has("inspector"), json=sides)

    def call_and_inspect(self):
        self.call_match()
        self.inspect()

    def call_badly(self):
        rng = self.rng
        operation, method, action = rng.choice([("call_match_to_inspection", "POST", "call"), ("undo_match_call", "DELETE", "call"), ("set_match_inspection", "PUT", "inspection")])
        body = {"json": {"red_inspected": True}} if action == "inspection" else {}
        self.record(operation, method, f"/matches/{rng.choice(ODD_PATH_IDS)}/{action}", rng.choice(["admin", "admin", None]), **body)

    def inspect_badly(self):
        rng = self.rng
        path = f"/matches/{self.some_match('CALLED')}/inspection"
        if rng.random() < 0.3:
            return self.record("set_match_inspection", "PUT", path, rng.choice(["inspector", None]), raw_body=rng.choice(BROKEN_BODIES))
        self.record("set_match_inspection", "PUT", path, "inspector", json={"red_inspected": rng.choice(ODD_BOOLEANS), "blue_inspected": rng.choice([True, *ODD_BOOLEANS]), "phase": "ready"})

    def rename_unrecorded(self):
        rng = self.rng
        model, path, name = rng.choice([(m.Athlete, "athletes", rng.choice(FIRST_NAMES) + " Nuevo"), (m.Club, "clubs", f"Club nuevo {rng.randrange(10**6)}")])
        self.call_unrecorded("PATCH", f"/{path}/{rng.choice(self.read_ids(model))}", {"name": name})

    def of_the_live_board(self):
        return [self.see_board] * 3 + [self.see_match] * 3 + [self.see_matches_of_a_fighter] * 2 + [self.see_athlete_matches, self.see_club_matches, self.see_club_matches, self.fail_to_watch, self.watch]

    def of_calls(self):
        return [self.call_match] * 4 + [self.inspect] * 5 + [self.call_and_inspect] * 2 + [self.undo_call] * 2 + [self.call_badly, self.inspect_badly]

    def start_the_tournament(self):
        self.play_some(4, self.of_the_live_board())
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc)
        self.watch(self.main)
        self.start_without_recording()
        self.see_board()

    def play(self):
        if not self.read_matches():
            return
        self.call_match()
        self.inspect()
        self.undo_call()
        self.see_match()
        self.see_matches_of_a_fighter()
        self.see_club_matches()
        fighting = [self.play_a_match] * 12 + [self.happen_unrecorded] * 3
        moving = [self.reorder_queue, self.move_match, self.move_match, self.update_area, self.create_area, self.assign_areas, self.delete_area, self.rename_unrecorded, self.rename_unrecorded]
        self.play_some(self.rng.randint(45, 65), self.of_the_live_board() + self.of_calls() + fighting + moving)

    def close(self):
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        if self.read_matches():
            self.play_some(3, self.of_calls())
        self.play_some(3, self.of_the_live_board())
        self.record("get_live_board", "GET", f"/tournaments/{self.main}/live")


class ExhibitionGameRecorder(LiveGameRecorder):
    kind = "exhibition-"
    sizes_with_many_champions_without_fight = [1, 1, 1, 1, 2, 2, 3, 4, 5]
    more_categories = [(m.Gender.MALE, 0, 40), (m.Gender.MALE, 1, 50), (m.Gender.FEMALE, 0, 40), (m.Gender.FEMALE, 1, 50.5)]

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"exhibition-{seed}")

    def build_structure(self, tournament, main):
        super().build_structure(tournament, main)
        if main:
            tournament.age_divisions[1].weight_limits = [m.WeightLimit(gender=gender, position=position, upper_limit=limit) for gender, position, limit in self.more_categories]

    def register_athletes(self, tournament):
        usual_sizes = CATEGORY_SIZES[:]
        CATEGORY_SIZES[:] = self.sizes_with_many_champions_without_fight
        super().register_athletes(tournament)
        CATEGORY_SIZES[:] = usual_sizes

    def play_some(self, count, actions):
        for action in self.rng.choices(actions, k=count):
            FrozenClock.now += timedelta(minutes=self.rng.randint(0, 4), seconds=self.rng.randint(1, 59), milliseconds=self.rng.randint(0, 999))
            action()

    def some_other_tournament(self):
        return self.rng.choice([self.main] * 12 + [self.draft, self.open_tournament, self.rng.choice(ODD_PATH_IDS)])

    def champions(self):
        found = self.call_unrecorded("GET", f"/tournaments/{self.main}/exhibition-candidates", accepted=(200, 409))
        return sorted({champion["id"] for champion in found}) if isinstance(found, list) else []

    def exhibitions(self):
        with self.sessions() as session:
            return [bracket.id for bracket in session.query(m.Bracket).filter_by(category_id=None).order_by(m.Bracket.id)]

    def see_candidates(self):
        self.record("list_exhibition_candidates", "GET", f"/tournaments/{self.some_other_tournament()}/exhibition-candidates", self.who_manages())

    def arrange(self):
        rng = self.rng
        champions = self.champions()
        if len(champions) < 2:
            champions = rng.sample(self.read_ids(m.Athlete), 2)
        chosen = rng.sample(champions, rng.randint(2, min(len(champions), 7)))
        if rng.random() < 0.12:
            chosen.insert(rng.randrange(len(chosen) + 1), rng.choice([999999, rng.choice([athlete for athlete in self.read_ids(m.Athlete) if athlete not in chosen] or [999998])]))
        extras = {"name": rng.choice([None, "Gala", " Exhibición 2 ", "Exhibición 3", "🥋 Final"]), "area_id": rng.choice([None, *self.areas_of(self.main) * 3, 999999])}
        body = {"athlete_ids": chosen} | {name: extras[name] for name in rng.sample(list(extras), rng.choice([0, 0, 1, 2]))}
        self.record("create_exhibition_bracket", "POST", f"/tournaments/{self.some_other_tournament()}/exhibition-brackets", self.who_manages(), json=body)

    def arrange_badly(self):
        rng = self.rng
        path = f"/tournaments/{self.main}/exhibition-brackets"
        if rng.random() < 0.2:
            return self.record("create_exhibition_bracket", "POST", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        odd = {"athlete_ids": rng.choice([None, 5, [], [1], [1, 1], [1, 2, 1], [rng.choice([0, *ODD_NUMBERS]), rng.choice([0, *ODD_NUMBERS])]]), "name": rng.choice(["", "  ", 5, "x" * 61]), "area_id": rng.choice([0, *ODD_NUMBERS[1:]])}
        self.record("create_exhibition_bracket", "POST", path, "admin", json={name: odd[name] for name in rng.sample(list(odd), rng.choice([1, 2, 3]))})

    def see_exhibitions(self):
        self.record("list_exhibition_brackets", "GET", f"/tournaments/{self.some_other_tournament()}/exhibition-brackets", self.who_reads())

    def some_exhibition(self):
        return self.rng.choice(self.exhibitions() * 6 + self.read_ids(m.Bracket)[:1] + [self.rng.choice(ODD_PATH_IDS)])

    def see_exhibition(self):
        self.record("get_exhibition_bracket", "GET", f"/exhibition-brackets/{self.some_exhibition()}", self.who_reads())

    def remove_exhibition(self):
        self.record("delete_exhibition_bracket", "DELETE", f"/exhibition-brackets/{self.some_exhibition()}", self.who_manages())

    def some_result(self):
        with self.sessions() as session:
            latest = [match.id for match in session.query(m.Match).filter(m.Match.finished_at.is_not(None)).order_by(m.Match.finished_at.desc()).limit(3)]
        matches = self.read_matches()
        return self.rng.choice([match for match in matches if match["id"] in latest] * len(matches) + matches)

    def rounds_for(self, winner):
        rng = self.rng
        rounds = [winner, winner] if rng.random() < 0.6 else rng.sample([winner, not winner], 2) + [winner]
        if rng.random() < 0.15:
            rounds.append(rng.choice([True, False]))
        if rng.random() < 0.15:
            rounds.pop()
        scores = [(rng.randint(6, 20), rng.randint(-2, 5)) for _ in rounds]
        return [{"red_points": high if red_wins else low, "blue_points": low if red_wins else high} for red_wins, (high, low) in zip(rounds, scores)]

    def correct(self):
        rng = self.rng
        match = self.some_result()
        red_wins = rng.random() < 0.5
        winner, loser = (match["red"], match["blue"]) if red_wins else (match["blue"], match["red"])
        body = {"round_scores": self.rounds_for(red_wins)}
        if rng.random() < 0.4:
            body |= {"round_scores": rng.choice([[], self.rounds_for(red_wins), self.rounds_for(red_wins)[:1], self.rounds_for(not red_wins)[:1]]), "win_method": rng.choice(["withdrawal", "disqualification"]), "winner_id": winner}
        elif rng.random() < 0.3:
            body |= {"win_method": "points", "winner_id": rng.choice([winner, winner, loser])}
        self.record("create_match_correction", "POST", f"/matches/{match['id']}/corrections", self.who_manages(), json=body)

    def correct_badly(self):
        rng = self.rng
        path = f"/matches/{self.some_result()['id'] if rng.random() < 0.85 else rng.choice(ODD_PATH_IDS)}/corrections"
        if rng.random() < 0.2:
            return self.record("create_match_correction", "POST", path, rng.choice(["admin", None]), raw_body=rng.choice(BROKEN_BODIES))
        odd = {
            "round_scores": rng.choice([None, "x", [5], [{}], [{"red_points": rng.choice(ODD_NUMBERS), "blue_points": 1}], [{"red_points": 1, "blue_points": 1}], [{"red_points": 5, "blue_points": 1}] * 21]),
            "win_method": rng.choice([None, "otro", 3, "withdrawal"]), "winner_id": rng.choice([None, 0, 999999, *ODD_NUMBERS]),
        }
        self.record("create_match_correction", "POST", path, "admin", json={name: odd[name] for name in rng.sample(list(odd), rng.choice([1, 2, 3, 3]))})

    def see_corrections(self):
        number = self.some_result()["id"] if self.rng.random() < 0.93 else self.rng.choice(ODD_PATH_IDS)
        self.record("list_match_corrections", "GET", f"/matches/{number}/corrections", self.who_manages())

    def see_results(self):
        operation, reading = self.rng.choice([("list_tournament_podiums", "podiums"), ("get_tournament_ranking", "ranking")])
        self.record(operation, "GET", f"/tournaments/{self.main}/{reading}")

    def of_exhibitions(self):
        return [self.see_candidates] * 2 + [self.arrange] * 5 + [self.arrange_badly] * 2 + [self.see_exhibitions] * 2 + [self.see_exhibition] * 3 + [self.remove_exhibition] * 3

    def of_corrections(self):
        return [self.correct] * 9 + [self.correct_badly] * 2 + [self.see_corrections] * 3

    def of_everything_else(self):
        return [self.play_a_match] * 16 + [self.call_and_inspect] * 2 + [self.see_board, self.see_queue, self.see_results, self.see_results, self.see_match, self.move_match, self.delete_area, self.create_area]

    def start_the_tournament(self):
        self.see_candidates()
        self.arrange()
        self.see_exhibitions()
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc)
        self.start_without_recording()

    def play(self):
        if not self.read_matches():
            return
        self.arrange()
        self.see_exhibition()
        self.play_some(8, [self.play_a_match])
        self.correct()
        self.see_corrections()
        self.play_some(self.rng.randint(55, 75), self.of_exhibitions() + self.of_corrections() + self.of_everything_else())
        self.remove_exhibition()

    def close(self):
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        if self.read_matches():
            self.play_some(3, self.of_corrections())
        self.play_some(4, self.of_exhibitions())
        self.record("list_exhibition_brackets", "GET", f"/tournaments/{self.main}/exhibition-brackets")
        self.record("list_tournament_podiums", "GET", f"/tournaments/{self.main}/podiums")


class AwardGameRecorder(ExhibitionGameRecorder):
    kind = "award-"
    sizes_with_many_champions_without_fight = [1, 2, 2, 3, 4, 4, 5, 7, 8, 9]
    odd_scores = [None, "7.5", "7,5", True, [], -0.1, 10.1, 7.83555, "nan", "inf", "", 0, 10]

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"award-{seed}")

    def register_athletes(self, tournament):
        super().register_athletes(tournament)
        with self.sessions() as session:
            clubs = [club.id for club in session.query(m.Club).order_by(m.Club.id)]
            for category in session.query(m.Category).filter_by(tournament_id=tournament, discipline=m.Discipline.POOMSAE).order_by(m.Category.id).all():
                for _ in range(self.rng.choice([0, 0, 1, 3])):
                    athlete = m.Athlete(name=f"{self.rng.choice(FIRST_NAMES)} {self.rng.choice(LAST_NAMES)}", birth_date=date(TOURNAMENT_DAY.year - 10, 6, 1), gender=category.gender, grade=m.Grade.KUP_10, weight_kg=40, club_id=self.rng.choice(clubs))
                    session.add(m.Registration(athlete=athlete, category_id=category.id, club_id=athlete.club_id, weigh_in_status=m.WeighInStatus.NOT_REQUIRED))
                    session.flush()
            session.commit()

    def who_awards(self):
        return self.rng.choice(["weigher"] * 8 + ["admin"] * 3 + ["chief"] * 2 + [self.rng.choice([None, "inspector", "table", "inactive_table", "expired", "garbage"])])

    def competitors(self, *wanted):
        with self.sessions() as session:
            found = [
                {"id": r.id, "category": r.category_id, "score": r.poomsae_score and r.poomsae_score.score, "state": "scored" if r.poomsae_score else "absent" if r.poomsae_absence else "waiting"}
                for r in session.query(m.Registration).join(m.Category).filter(m.Category.discipline == m.Discipline.POOMSAE).order_by(m.Registration.id)
            ]
        return [competitor for competitor in found if not wanted or competitor["state"] in wanted]

    def some_competitor(self, *wanted):
        choice = self.rng.random()
        if choice > 0.96:
            return {"id": self.rng.choice(ODD_PATH_IDS), "category": None, "score": None}
        if choice > 0.92:
            return {"id": self.rng.choice(self.read_ids(m.Registration)), "category": None, "score": None}
        return self.rng.choice((self.competitors(*wanted) if choice < 0.8 else []) or self.competitors() or [{"id": 999999, "category": None, "score": None}])

    def some_score(self, competitor):
        rivals = [rival["score"] for rival in self.competitors("scored") if rival["category"] == competitor["category"]]
        return self.rng.choice([round(self.rng.uniform(4, 10), 4)] * 6 + [self.rng.choice([6, 7, 8, 7.9999, 5.9999, 0, 10])] + rivals[:1] + [competitor["score"]] * (competitor["score"] is not None))

    def score(self):
        competitor = self.some_competitor("waiting")
        self.record("record_score", "PUT", f"/registrations/{competitor['id']}/poomsae-score", self.who_has("table"), json={"score": self.some_score(competitor)})

    def score_again(self):
        competitor = self.some_competitor("scored")
        self.record("record_score", "PUT", f"/registrations/{competitor['id']}/poomsae-score", self.who_has("table"), json={"score": self.some_score(competitor)})

    def mark_absent(self):
        self.record("mark_absence", "PUT", f"/registrations/{self.some_competitor('waiting', 'absent')['id']}/poomsae-absence", self.who_has("table"), json={"reason": self.rng.choice(["no_show", "withdrawn"])})

    def clear_absent(self):
        self.record("clear_absence", "DELETE", f"/registrations/{self.some_competitor('absent')['id']}/poomsae-absence", self.who_has("table"))

    def correct_score(self):
        competitor = self.some_competitor("scored")
        self.record("create_poomsae_score_correction", "POST", f"/registrations/{competitor['id']}/poomsae-score/corrections", self.who_manages(), json={"score": self.rng.choice([None, *[self.some_score(competitor)] * 3])})

    def score_badly(self):
        rng = self.rng
        operation, method, path, body, who = rng.choice([
            ("record_score", "PUT", "poomsae-score", {"score": rng.choice(self.odd_scores)}, "table"),
            ("create_poomsae_score_correction", "POST", "poomsae-score/corrections", {"score": rng.choice(self.odd_scores)}, "admin"),
            ("mark_absence", "PUT", "poomsae-absence", {"reason": rng.choice([None, "", "NO_SHOW", 1, "otro"])}, "table"),
        ])
        content = {"raw_body": rng.choice(BROKEN_BODIES)} if rng.random() < 0.25 else {"json": rng.choice([body, body, body, {}])}
        self.record(operation, method, f"/registrations/{self.some_competitor()['id']}/{path}", rng.choice([who, who, None]), **content)

    def see_score_corrections(self):
        self.record("list_poomsae_score_corrections", "GET", f"/registrations/{self.some_competitor('scored')['id']}/poomsae-score/corrections", self.who_manages())

    def see_ranking(self):
        rng = self.rng
        with self.sessions() as session:
            poomsae = [category.id for category in session.query(m.Category).filter_by(tournament_id=self.main, discipline=m.Discipline.POOMSAE).order_by(m.Category.id)]
        category = rng.choice(poomsae) if rng.random() < 0.85 else rng.choice([rng.choice(self.read_ids(m.Category)), rng.choice(ODD_PATH_IDS)])
        self.record("get_poomsae_ranking", "GET", f"/categories/{category}/poomsae-ranking", self.who_reads())

    def see_awards(self):
        self.record("list_awards", "GET", f"/tournaments/{self.some_other_tournament()}/awards", self.who_awards())

    def some_registration(self, delivered):
        with self.sessions() as session:
            found = session.query(m.Registration).filter(m.Registration.award_delivered_at.is_not(None) if delivered else True).order_by(m.Registration.id).all()
            wanted = [registration.id for registration in found]
        return self.rng.choice(wanted) if wanted and self.rng.random() < 0.95 else self.rng.choice(ODD_PATH_IDS)

    def deliver(self):
        self.record("mark_award_delivered", "PUT", f"/registrations/{self.some_registration(delivered=self.rng.random() < 0.15)}/award", self.who_awards())

    def undeliver(self):
        self.record("unmark_award_delivered", "DELETE", f"/registrations/{self.some_registration(delivered=self.rng.random() < 0.85)}/award", self.who_awards())

    def see_scoresheet(self):
        rng = self.rng
        category = rng.choice(self.read_ids(m.Category, tournament_id=self.main)) if rng.random() < 0.93 else rng.choice([rng.choice(self.read_ids(m.Category)), rng.choice(ODD_PATH_IDS)])
        self.record("get_scoresheet", "GET", f"/categories/{category}/scoresheet", rng.choice([self.who_awards(), self.who_has("table")]))

    def of_poomsae(self):
        return [self.score] * 9 + [self.score_again] * 2 + [self.mark_absent] * 3 + [self.clear_absent] * 2 + [self.correct_score] * 5 + [self.score_badly] * 3 + [self.see_score_corrections] * 2 + [self.see_ranking] * 4

    def of_awards(self):
        return [self.see_awards] * 4 + [self.deliver] * 7 + [self.undeliver] * 3 + [self.see_scoresheet] * 4

    def start_the_tournament(self):
        self.play_some(4, [self.score, self.mark_absent, self.see_ranking, self.see_awards, self.deliver, self.see_scoresheet])
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc)
        self.start_without_recording()

    def play(self):
        self.see_awards()
        self.play_some(4, [self.score])
        self.correct_score()
        fighting = [self.play_a_match] * 22 + [self.see_results] * 2 + [self.see_board]
        if self.read_matches():
            fighting += [self.correct] * 2
        self.play_some(self.rng.randint(60, 85), self.of_poomsae() + self.of_awards() + fighting)
        self.play_some(4, [self.see_awards, self.see_scoresheet])

    def close(self):
        with self.sessions() as session:
            session.get(m.Tournament, self.main).stored_status = m.TournamentStatus.FINISHED
            session.commit()
        self.play_some(4, self.of_poomsae())
        self.play_some(5, self.of_awards())
        self.record("list_awards", "GET", f"/tournaments/{self.main}/awards", "weigher")


class ClosingGameRecorder(AwardGameRecorder):
    kind = "closing-"
    sizes_with_many_champions_without_fight = [0, 0, 1, 1, 2, 2, 3]
    family_names = ["Familia Quispe", "Ñusta & Cía", 'Óscar "Oso"', "<b>Luz</b>", None, "", "Dojang D'Arco"]
    failures = [{"status": 400, "message": "email is not valid"}, {"status": 400}, {"status": 401, "message": "Key not found"}, {"status": 403}, {"status": 429, "message": "despacio"}, {"status": 500, "message": "caído"}, {"status": 503, "message": "x" * 400}]

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"closing-{seed}")
        self.failing_rate = self.rng.choice([0, 0.2, 0.6])
        self.without_key_rate = self.rng.choice([0, 0, 0.5])
        self.always_refused = self.rng.choice([{}, {"familia0@correo.example": self.failures[0]}])

    def register_athletes(self, tournament):
        super().register_athletes(tournament)
        rng = self.rng
        with self.sessions() as session:
            accounts = [
                m.Account(firebase_uid=f"uid-{number}", email=f"familia{number}@correo.example", name=rng.choice(self.family_names), is_active=rng.random() > 0.15, created_at=datetime(2026, 1, 1))
                for number in range(rng.choice([0, 2, 4, 7]))
            ]
            session.add_all(accounts)
            session.flush()
            athletes = session.query(m.Athlete).order_by(m.Athlete.id).all()
            for athlete in athletes:
                if accounts and rng.random() < 0.7:
                    athlete.account_id = rng.choice(accounts).id
            categories = [category.id for category in session.query(m.Category).filter_by(tournament_id=self.open_tournament).order_by(m.Category.id)]
            for athlete in rng.sample(athletes, min(len(athletes), rng.randint(0, 6))):
                session.add(m.Registration(athlete_id=athlete.id, category_id=rng.choice(categories), club_id=athlete.club_id))
                session.flush()
            session.commit()

    def record(self, operation, method, path, who=None, **body):
        settings = {"BREVO_API_KEY": None} if self.rng.random() < self.without_key_rate else {}
        configure(settings)
        response = super().record(operation, method, path, who, **body)
        if settings:
            self.steps[-1]["settings"] = settings
        return response

    def lap(self):
        rng = self.rng
        settings = {}
        if rng.random() < self.without_key_rate:
            settings["BREVO_API_KEY"] = None
        if rng.random() < 0.2:
            settings["ORGANIZER_EMAIL"] = None
        with self.sessions() as session:
            addresses = [account.email for account in session.query(m.Account).order_by(m.Account.id)] + ["organizador@torneo.example"]
        answers = {address: rng.choice(self.failures) for address in addresses if rng.random() < self.failing_rate} | self.always_refused
        current = self.read_tables()
        step = {"operation": "closing_emails", "now": FrozenClock.now.isoformat().replace("+00:00", "Z"), "method": "", "path": "", "who": None}
        unrecorded = self.changes_between(self.last_seen, current)
        if unrecorded:
            step["before"] = unrecorded
        configure(settings)
        step["settings"] = settings
        step["wake"] = {"answers": answers, "sends": run_lap(self.sessions, FrozenClock.now, answers)}
        self.last_seen = self.read_tables()
        effect = self.changes_between(current, self.last_seen)
        if effect:
            step["changes"] = effect
        self.steps.append(step)

    def some_outbox(self):
        return self.rng.choice([self.main] * 8 + [self.open_tournament] * 5 + [self.draft, self.rng.choice(ODD_PATH_IDS)])

    def see_outbox(self):
        self.record("list_outbox", "GET", f"/tournaments/{self.some_outbox()}/outbox", self.who_manages())

    def retry(self):
        self.record("retry_outbox", "POST", f"/tournaments/{self.some_outbox()}/outbox/retry", self.who_manages())

    def finish(self):
        self.record("finish_tournament", "POST", f"/tournaments/{self.some_other_tournament()}/finish", self.who_manages())

    def move_deadline(self):
        moment = (FrozenClock.now + timedelta(days=self.rng.randint(-1, 9))).isoformat()
        self.record("update_tournament", "PATCH", f"/tournaments/{self.rng.choice([self.draft, self.open_tournament])}", self.who_manages(), json={"registration_deadline": moment})

    def move_registration(self):
        tournament, action = self.rng.choice([(self.draft, "open"), (self.draft, "open"), (self.open_tournament, "close"), (self.draft, "close")])
        self.record(f"{action}_registration", "POST", f"/tournaments/{tournament}/{action}-registration", self.who_manages())

    def of_emails(self):
        return [self.lap] * 6 + [self.see_outbox] * 3 + [self.retry] * 3 + [self.move_deadline, self.move_registration]

    def start_the_tournament(self):
        self.lap()
        self.see_outbox()
        self.finish()
        FrozenClock.now = datetime(2026, 9, 30, 23, 50, tzinfo=timezone.utc)
        self.play_some(4, [self.lap, self.finish, self.move_deadline, self.move_registration])
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(milliseconds=self.rng.choice([-1, 0]))
        self.lap()
        FrozenClock.now = datetime(2026, 10, 1, 0, 1, tzinfo=timezone.utc)
        self.play_some(3, self.of_emails())
        self.start_without_recording()

    def finish_what_is_left(self):
        rng = self.rng
        for competitor in self.competitors("waiting"):
            if rng.random() < 0.95:
                self.call_unrecorded("PUT", f"/registrations/{competitor['id']}/poomsae-absence", {"reason": "no_show"}, accepted=(200, 409))
        while ready := [match for match in self.read_matches() if match["ready"]]:
            if rng.random() < 0.02:
                break
            FrozenClock.now += timedelta(seconds=rng.randint(30, 200))
            self.call_unrecorded("POST", f"/matches/{ready[0]['id']}/forfeit", {"athlete_id": rng.choice([ready[0]["red"], ready[0]["blue"]])})

    def play(self):
        self.see_outbox()
        self.play_some(self.rng.randint(35, 55), self.of_emails() * 2 + [self.finish] * 4 + [self.arrange] + [self.play_a_match] * 10 + [self.score] * 5 + [self.mark_absent])
        self.lap()
        self.retry()
        self.lap()
        self.finish_what_is_left()

    def close(self):
        self.record("finish_tournament", "POST", f"/tournaments/{self.main}/finish", self.rng.choice(["admin", "chief"]))
        self.play_some(6, self.of_emails() + [self.finish] * 2)
        self.record("list_outbox", "GET", f"/tournaments/{self.main}/outbox", "admin")


class AccountGameRecorder(RegistrationGameRecorder):
    kind = "account-"
    families = ["ana", "beto", "caro", "dani"]
    names = ["Ana Quispe", "Ñusta & Cía", " Beto ", "", None, 5, "🥋" * 121, "Dojang D'Arco"]
    odd_tokens = [
        {"claims": {"exp": {"secondsFromNow": -40}}}, {"claims": {"iat": {"secondsFromNow": 40}}}, {"claims": {"auth_time": {"secondsFromNow": 40}}}, {"claims": {"aud": "otro-proyecto"}}, {"claims": {"iss": "https://otro.example/"}},
        {"claims": {"email_verified": False}}, {"claims": {"email": None}}, {"claims": {"sub": ""}}, {"claims": {"auth_time": None}}, {"signedWith": "clave-ajena"}, {"kid": "clave-ajena"}, {"kid": None}, {"tamperedWith": {"sub": "uid-ana"}},
    ]

    def __init__(self, seed):
        super().__init__(seed)
        self.rng = random.Random(f"account-{seed}")
        self.id_token_changes = {}
        Google(lambda: FrozenClock.now)

    def set_up(self):
        super().set_up()
        rng = self.rng
        with self.sessions() as session:
            accounts = [m.Account(firebase_uid=f"uid-{family}", email=f"{family}@correo.example", name=None, is_active=True, created_at=datetime(2025, 10, 1)) for family in self.families[:3]]
            session.add_all(accounts)
            session.flush()
            for athlete in session.query(m.Athlete).order_by(m.Athlete.id):
                if rng.random() < 0.6:
                    athlete.account_id = rng.choice(accounts).id
            session.commit()

    def token_of(self, who):
        return id_token(who.removeprefix(FAMILY_USER), **self.id_token_changes) if who.startswith(FAMILY_USER) else super().token_of(who)

    def record_as_family(self, family, operation, method, path, id_token=None, **body):
        self.id_token_changes = id_token or {}
        response = self.record(operation, method, f"/account{path}", FAMILY_USER + family, **body)
        if id_token:
            self.steps[-1]["id_token"] = id_token
        self.id_token_changes = {}
        return response

    def some_family(self):
        return self.rng.choice(self.families[:3] * 4 + self.families[3:])

    def athletes_of(self, family):
        with self.sessions() as session:
            return [athlete for athlete, in session.query(m.Athlete.id).join(m.Account, m.Athlete.account_id == m.Account.id).filter(m.Account.firebase_uid == f"uid-{family}").order_by(m.Athlete.id)]

    def athlete_for(self, family):
        return self.rng.choice(self.athletes_of(family) or self.read_ids(m.Athlete)) if self.rng.random() < 0.88 else self.rng.choice([*self.read_ids(m.Athlete), self.rng.choice(ODD_PATH_IDS)])

    def enter(self):
        rng = self.rng
        family = self.some_family()
        changes = {"claims": {"name": rng.choice(self.names)}} if rng.random() < 0.6 else {"claims": {"email": f"{family.upper()}@correo.example"}} if rng.random() < 0.5 else None
        self.record_as_family(family, "read_my_account", "GET", "", id_token=changes)

    def enter_badly(self):
        rng = self.rng
        operation, method, path = rng.choice([("read_my_account", "GET", ""), ("list_my_athletes", "GET", "/athletes"), ("list_my_registrations", "GET", "/registrations"), ("read_my_athlete", "GET", f"/athletes/{self.some_athlete()}"), ("delete_my_registration", "DELETE", f"/registrations/{rng.choice(self.read_ids(m.Registration))}")])
        if rng.random() < 0.6:
            return self.record_as_family(self.some_family(), operation, method, path, id_token=rng.choice(self.odd_tokens))
        self.record(operation, method, f"/account{path}", rng.choice([*NOT_ALLOWED, "table", "admin"]))

    def go_elsewhere(self):
        rng = self.rng
        operation, path = rng.choice([("get_tournament", f"/tournaments/{self.some_tournament()}"), ("list_athletes", "/athletes"), ("read_current_user", "/auth/me"), ("list_clubs", "/clubs"), ("list_accounts", "/accounts"), ("list_category_registrants", f"/categories/{self.some_category()}/registrants")])
        self.record(operation, "GET", path, FAMILY_USER + self.some_family())

    def list_mine(self):
        self.record_as_family(self.some_family(), "list_my_athletes", "GET", "/athletes")

    def see_mine(self):
        family = self.some_family()
        self.record_as_family(family, "read_my_athlete", "GET", f"/athletes/{self.athlete_for(family)}")

    def create_mine(self):
        rng = self.rng
        body = self.athlete_values()
        if rng.random() < 0.4:
            odd = self.odd_athlete_values()
            taken = [ci for ci, in self.rows_of(m.Athlete.ci) if ci]
            body |= rng.choice([{"club_id": 999}, {"ci": rng.choice(taken or ["7000000"]).lower(), "has_no_ci": False}, {"account_id": 1, "id": 1}, {name: odd[name] for name in rng.sample(list(odd), 2)}])
        elif rng.random() < 0.4:
            name, birth_date = rng.choice(self.rows_of(m.Athlete.name, m.Athlete.birth_date))
            body |= {"name": self.retouched(name), "birth_date": birth_date.isoformat()}
        content = {"raw_body": rng.choice(BROKEN_BODIES)} if rng.random() < 0.07 else {"json": body}
        self.record_as_family(self.some_family(), "create_my_athlete", "POST", "/athletes", **content)

    def edit_mine(self):
        rng = self.rng
        family = self.some_family()
        values = self.odd_athlete_values() if rng.random() < 0.12 else self.athlete_values()
        names = rng.sample(["name", "ci", "height_cm", "club_id", "gender", "grade", "grade", "birth_date", "weight_kg", "weight_kg", "weight_kg"], rng.choice([0, 1, 1, 2, 2, 3]))
        body = {name: value for name, value in values.items() if name in names or (name == "has_no_ci" and "ci" in names)}
        if rng.random() < 0.1:
            body |= {"ci": rng.choice([ci for ci, in self.rows_of(m.Athlete.ci) if ci] or ["7000000"]), "has_no_ci": False}
        path = f"/athletes/{self.athlete_for(family)}"
        response = self.record_as_family(family, "update_my_athlete", "PATCH", path + rng.choice(["", "", "?confirm_withdrawal=true", "?confirm_withdrawal=no", "?confirm_withdrawal=si"]), json=body)
        if response.status_code == 409 and "Hay que confirmar" in response.text:
            self.record_as_family(family, "update_my_athlete", "PATCH", f"{path}?confirm_withdrawal=yes", json=body)

    def take_mine_out_of_a_category(self):
        rng = self.rng
        registered = self.registered_with_family()
        if not registered:
            return
        athlete, family = rng.choice(registered)
        body = rng.choice([{"weight_kg": 26}, {"weight_kg": 90}, {"grade": "dan"}, {"birth_date": "2017-01-01"}, {"gender": "female"}, {"gender": "male"}])
        for query in ("", "?confirm_withdrawal=true"):
            self.record_as_family(family, "update_my_athlete", "PATCH", f"/athletes/{athlete}{query}", json=body)

    def registered_with_family(self):
        with self.sessions() as session:
            rows = session.query(m.Registration.athlete_id, m.Account.firebase_uid).join(m.Athlete, m.Registration.athlete_id == m.Athlete.id).join(m.Account, m.Athlete.account_id == m.Account.id).order_by(m.Registration.id).all()
        return [(athlete, uid.removeprefix("uid-")) for athlete, uid in rows if uid.startswith("uid-")]

    def see_where_mine_fits(self):
        rng = self.rng
        family = self.some_family()
        tournament = rng.choice([self.main, self.open_tournament, self.draft, self.diamond, self.diamond]) if rng.random() < 0.9 else rng.choice(ODD_QUERY_NUMBERS)
        self.record_as_family(family, "list_my_athlete_eligible_categories", "GET", f"/athletes/{self.athlete_for(family)}/eligible-categories" + (f"?tournament_id={tournament}" if rng.random() < 0.95 else ""))

    def list_my_registrations(self):
        rng = self.rng
        filters = rng.choice(["", "", f"?tournament_id={self.diamond}", f"?tournament_id={self.main}", f"?tournament_id={self.open_tournament}", f"?tournament_id={rng.choice(ODD_QUERY_NUMBERS)}"])
        self.record_as_family(self.some_family(), "list_my_registrations", "GET", f"/registrations{filters}")

    def enroll_mine(self):
        rng = self.rng
        family = self.some_family()
        athlete = rng.choice(self.athletes_of(family) or self.read_ids(m.Athlete)) if rng.random() < 0.9 else self.some_athlete()
        fitting = self.fitting_categories(athlete, rng.choice([self.main, self.open_tournament, self.diamond, self.diamond, self.draft]))
        category = rng.choice(fitting) if fitting and rng.random() < 0.85 else self.some_category()
        body = {"athlete_id": athlete, "category_id": category} | rng.choice([{}, {}, {}, {"registered_by_account_id": 1}, {rng.choice(["athlete_id", "category_id"]): rng.choice([0, 999999, *ODD_NUMBERS])}])
        self.record_as_family(family, "create_my_registration", "POST", "/registrations", json=body)

    def withdraw_mine(self):
        rng = self.rng
        with self.sessions() as session:
            mine = [(number, uid.removeprefix("uid-")) for number, uid in session.query(m.Registration.id, m.Account.firebase_uid).join(m.Athlete, m.Registration.athlete_id == m.Athlete.id).join(m.Account, m.Athlete.account_id == m.Account.id).order_by(m.Registration.id) if uid.startswith("uid-")]
        number, family = rng.choice(mine) if mine and rng.random() < 0.8 else (rng.choice([*self.read_ids(m.Registration), *ODD_PATH_IDS]), self.some_family())
        self.record_as_family(family, "delete_my_registration", "DELETE", f"/registrations/{number}")

    def search_accounts(self):
        query = self.rng.choice([None, "", "ana", "ANA", "correo", " nusta ", "quispe", "nadie", "familia", "d'arco"])
        self.record("list_accounts", "GET", "/accounts" if query is None else f"/accounts?{urlencode({'q': query})}", self.who_manages())

    def some_account(self):
        return self.rng.choice(self.read_ids(m.Account)) if self.rng.random() < 0.9 else self.rng.choice(ODD_PATH_IDS)

    def edit_account(self):
        body = self.rng.choice([{"is_active": True}, {"is_active": True}, {"is_active": True}, {"is_active": False}, {"is_active": self.rng.choice(ODD_BOOLEANS)}, {}, {"is_active": True, "email": "x"}])
        self.record("update_account", "PATCH", f"/accounts/{self.some_account()}", self.who_manages(), json=body)

    def link(self):
        rng = self.rng
        athlete = self.some_athlete() if rng.random() < 0.92 else rng.choice(ODD_PATH_IDS)
        account = rng.choice(self.read_ids(m.Account)) if rng.random() < 0.85 else rng.choice([0, 999999, *ODD_NUMBERS])
        self.record("link_athlete_to_account", "PUT", f"/athletes/{athlete}/account", self.who_manages(), json=rng.choice([{"account_id": account}] * 5 + [{}]))

    def unlink(self):
        athlete = self.some_athlete() if self.rng.random() < 0.92 else self.rng.choice(ODD_PATH_IDS)
        self.record("unlink_athlete_from_account", "DELETE", f"/athletes/{athlete}/account", self.who_manages())

    def use_every_operation_once(self):
        for action in [self.enter, self.list_mine, self.see_mine, self.create_mine, self.edit_mine, self.see_where_mine_fits, self.list_my_registrations, self.enroll_mine, self.withdraw_mine, self.search_accounts, self.edit_account, self.link, self.unlink]:
            action()

    def play_some(self, count, weighing=False):
        family_actions = [self.enter, self.enter_badly, self.go_elsewhere, self.list_mine, self.see_mine, self.create_mine, self.create_mine, self.edit_mine, self.edit_mine, self.take_mine_out_of_a_category, self.see_where_mine_fits, self.list_my_registrations, self.enroll_mine, self.enroll_mine, self.enroll_mine, self.withdraw_mine]
        for action in self.rng.choices(family_actions * 2 + [self.search_accounts, self.edit_account, self.link, self.unlink, self.link, self.unlink, self.weigh_someone, self.register_someone], k=count):
            FrozenClock.now += timedelta(minutes=self.rng.randint(1, 60), milliseconds=self.rng.randint(0, 999))
            action()

    def go_to_the_weigh_in(self):
        FrozenClock.now = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(milliseconds=self.rng.choice([-1, 0, 0]))
        self.take_mine_out_of_a_category()
        self.enroll_mine()
        self.withdraw_mine()

    def close(self):
        super().close()
        self.record("list_accounts", "GET", "/accounts", "admin")


KINDS_OF_GAME = {"tournament": GameRecorder, "team": TeamGameRecorder, "structure": StructureGameRecorder, "people": PeopleGameRecorder, "registration": RegistrationGameRecorder, "area": AreaGameRecorder, "live": LiveGameRecorder, "exhibition": ExhibitionGameRecorder, "award": AwardGameRecorder, "closing": ClosingGameRecorder, "account": AccountGameRecorder}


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
