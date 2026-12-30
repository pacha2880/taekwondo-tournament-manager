import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import record_games as games

import jwt
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db, get_session_factory
from app.main import app
from app.models import TeamUser

games.FrozenClock.now = datetime(2026, 11, 15, 14, 0, tzinfo=timezone.utc)
EIGHT_HOURS = timedelta(hours=8)
FIVE_MINUTES = timedelta(minutes=5)
CHEAP_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
SPECIAL_TOKENS = {
    "inspector_claiming_admin": lambda now: {"sub": "inspector", "team": True, "roles": ["admin"]},
    "admin_from_team": lambda now: {"team": True},
    "expired_20_seconds_ago": lambda now: {"sub": "table", "team": True, "exp": now - timedelta(seconds=20)},
    "expired_40_seconds_ago": lambda now: {"exp": now - timedelta(seconds=40)},
    "expired_with_foreign_signature": lambda now: {"exp": now - FIVE_MINUTES},
    "issued_5_minutes_from_now": lambda now: {"iat": now + FIVE_MINUTES},
}


def token(who):
    if who not in SPECIAL_TOKENS:
        return games.token(who)
    now = datetime.now(timezone.utc)
    claims = {"sub": "admin", "iat": now, "exp": now + EIGHT_HOURS} | SPECIAL_TOKENS[who](now)
    secret = "otra-clave-que-no-es-la-del-servidor-123" if who.endswith("foreign_signature") else games.SECRET_KEY
    return jwt.encode(claims, secret, algorithm="HS256")


def first_mismatch(expected, received, where="body"):
    if isinstance(expected, dict) and isinstance(received, dict):
        for key, value in expected.items():
            if key not in received:
                return f"{where}.{key}: falta"
            if problem := first_mismatch(value, received[key], f"{where}.{key}"):
                return problem
        return None
    if isinstance(expected, list) and isinstance(received, list):
        if len(expected) != len(received):
            return f"{where}: se esperaban {len(expected)} elementos y llegaron {len(received)}"
        problems = (first_mismatch(left, right, f"{where}[{i}]") for i, (left, right) in enumerate(zip(expected, received)))
        return next(filter(None, problems), None)
    both_or_no_booleans = isinstance(expected, bool) == isinstance(received, bool)
    return None if expected == received and both_or_no_booleans else f"{where}: se esperaba {expected!r} y llegó {received!r}"


def stored_value(value):
    is_password = isinstance(value, str) and value.startswith(games.PASSWORD_MARK)
    return CHEAP_HASHER.hash(value.removeprefix(games.PASSWORD_MARK)) if is_password else value


def load_scene(engine, scene):
    connection = engine.raw_connection()
    for table, rows in scene.items():
        for row in rows:
            connection.execute(f"insert into {table} ({', '.join(row)}) values ({', '.join('?' * len(row))})", [stored_value(value) for value in row.values()])
    connection.commit()


def send(client, request):
    content_type = request.get("contentType", "application/json" if "body" in request else None)
    headers = {"Content-Type": content_type} if content_type else {}
    if "authorization" in request:
        headers["Authorization"] = request["authorization"]
    elif request["who"]:
        headers["Authorization"] = f"Bearer {token(request['who'])}"
    return client.request(request["method"], request["path"], content=request.get("body"), headers=headers)


def mismatch_in_tables(engine, case):
    connection = engine.raw_connection()
    for table, rows in case.get("after", {}).items():
        for row_id, expected in rows.items():
            row = connection.execute(f"select {', '.join(expected)} from {table} where id = ?", [int(row_id)]).fetchone()
            if row is None or list(row) != list(expected.values()):
                return f"{table} {row_id}: se esperaba {expected} y quedó {row}"
    for name, condition in (("firstRound", "= 1"), ("laterRounds", "> 1")):
        if name in case:
            statuses = [row[0] for row in connection.execute(f"select status from matches where round_number {condition} order by id")]
            if statuses != case[name]:
                return f"{name}: se esperaba {case[name]} y quedó {statuses}"
    return None


def mismatch_in_headers_and_text(response, case):
    for name, value in case.get("headers", {}).items():
        if response.headers.get(name) != value:
            return f"cabecera {name}: se esperaba {value} y llegó {response.headers.get(name)}"
    return next((f"no tiene que salir {hidden}" for hidden in case.get("absent", []) if hidden in response.text), None)


def mismatch_in_passwords(sessions, case):
    with sessions() as session:
        for user_id, password in case.get("passwords", {}).items():
            if not games.team._password_matches(session.get(TeamUser, int(user_id)).password_hash, password):
                return f"la contraseña guardada del usuario {user_id} no es {password}"
        hashes = [session.get(TeamUser, int(user_id)).password_hash for user_id in case.get("passwords", {})]
    return "dos contraseñas quedaron guardadas igual" if len(set(hashes)) < len(hashes) else None


def problem_in(case):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def test_db():
        with sessions() as session:
            yield session

    app.dependency_overrides = {get_db: test_db, get_session_factory: lambda: sessions}
    load_scene(engine, case["scene"])
    client = TestClient(app, raise_server_exceptions=False)
    for request in case.get("before", []) + [case["request"]]:
        response = send(client, request)
    if response.status_code != case["status"]:
        return f"se esperaba {case['status']} y llegó {response.status_code} {response.text[:200]}"
    wrong_body = first_mismatch(case["body"], games.with_readable_token(response.json())) if "body" in case else None
    return wrong_body or mismatch_in_headers_and_text(response, case) or mismatch_in_tables(engine, case) or mismatch_in_passwords(sessions, case)


if __name__ == "__main__":
    wrong = 0
    for case in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")):
        if problem := next(filter(None, (problem_in(case) for _ in range(case.get("repeat", 1)))), None):
            wrong += 1
            print(case["id"], problem)
    print(f"{wrong} casos no coinciden")
    sys.exit(bool(wrong))
