"""Modo caos: un organizador desordenado que usa la API en cualquier orden.

Hypothesis elige una secuencia de acciones (legales e ilegales para el estado del torneo), y después de cada una se
revisa la respuesta y la base. Si algo falla, Hypothesis achica la secuencia a la mínima que lo reproduce y la imprime.

    DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo_test .venv/bin/pytest -m chaos -q
    HYPOTHESIS_PROFILE=caos (igual, con el perfil largo)

Qué cuenta como romper:
- R1: un 5xx (o una excepción sin manejar).
- R2: un 4xx sin `detail` en texto, o con un valor de enum crudo (los 422 de formato traen la lista de FastAPI).
- R3: un código distinto del esperado para el estado del torneo (por ejemplo, un 2xx de una acción ilegal).
- R4: un 4xx que cambió algo en la base.
- Los invariantes de `invariants.py`, el estado del torneo que retrocede, y resultados que cambian ya finalizado.
"""

import random
from datetime import date, datetime, time, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from collections import Counter

from hypothesis import note
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule, run_state_machine_as_test
from sqlalchemy import select

from app.auth import create_access_token
from app.database import Base
from app.main import app
from app.models import (
    Athlete,
    Bracket,
    Category,
    Match,
    MatchStatus,
    Registration,
    RoundScore,
    Tournament,
    TournamentStatus,
    WeighInStatus,
)
from app.services import brackets
from tests.chaos.invariants import find_violations, lifecycle_regression
from tests.chaos.rules import GRADES, MATCH_STATUSES_WITHOUT_PENDING, athlete_fits, grade_range
from tests.conftest import TEST_NOW, close_test_database, database_is_sqlite, open_test_database

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(database_is_sqlite(), reason="el modo caos corre contra Postgres (DATABASE_URL); el CI lo corre"),
]

OPEN = TournamentStatus.REGISTRATION_OPEN
ADMIN_CORRECTS = (OPEN, TournamentStatus.WEIGH_IN)  # el admin inscribe y retira hasta iniciar (0.13.0)
RAW_ENUM_VALUES = sorted(
    {s.value for enum in (TournamentStatus, WeighInStatus, MatchStatus) for s in enum if "_" in s.value}
)
WITHOUT_FIGHT = (MatchStatus.BYE, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST)
MISSING_ID = 2_000_000_000
REACHED = Counter()  # estado más avanzado de cada ejemplo: muestra hasta dónde llega el caos


class SeededBracketRandom:
    """Reemplaza al módulo `random` de `app.services.brackets`: el sorteo sale del `random` global, que Hypothesis
    siembra en cada ejemplo, así una secuencia que falla se reproduce con la misma llave."""

    @staticmethod
    def Random(seed=None):
        return random.Random(random.getrandbits(64) if seed is None else seed)


def database_snapshot(db) -> list:
    return [
        db.execute(select(table).order_by(*table.primary_key.columns)).all() for table in Base.metadata.sorted_tables
    ]


class ChaosMachine(RuleBasedStateMachine):
    clock = None  # el FakeClock del test

    def __init__(self):
        super().__init__()
        self.clock.set(TEST_NOW)
        self.engine, self.Session = open_test_database()
        self.client = TestClient(app)
        self.client.__enter__()
        self.client.headers["Authorization"] = f"Bearer {create_access_token('admin')}"
        self.anonymous = TestClient(app)
        self.tournament_id = None
        self.club_ids = []
        self.athlete_ids = []
        self.hot_categories = []
        self.last_request = None
        self.highest_status = TournamentStatus.DRAFT
        self.finished_results = None
        self.athletes_created = 0

    def teardown(self):
        REACHED[self.highest_status.value] += 1
        self.client.__exit__(None, None, None)
        close_test_database(self.engine)

    # --- Requests y oráculo ---------------------------------------------------------------------------------------

    def request(self, method, url, expected=None, anonymous=False, **kwargs):
        mutating = method != "GET"
        before = self.snapshot() if mutating else None
        response = (self.anonymous if anonymous else self.client).request(method, url, **kwargs)
        note(f"{method} {url} {kwargs.get('json', '')} {kwargs.get('params', '')} -> {response.status_code} {response.text[:300]}")
        assert response.status_code < 500, f"R1: {method} {url} respondió {response.status_code}"
        if response.status_code >= 400:
            self.check_detail(response)
        if mutating and 400 <= response.status_code < 500:
            assert self.snapshot() == before, f"R4: {method} {url} respondió {response.status_code} y cambió la base"
        if expected is not None:
            assert response.status_code in expected, (
                f"R3: {method} {url} respondió {response.status_code}, se esperaba {sorted(expected)}: {response.text[:300]}"
            )
        if mutating:
            self.last_request = (method, url, kwargs)
        return response

    @staticmethod
    def check_detail(response):
        detail = response.json().get("detail")
        if response.status_code == 422 and isinstance(detail, list):
            assert all(error.get("msg") for error in detail), f"R2: 422 sin mensajes: {detail}"
            return
        assert isinstance(detail, str) and detail.strip(), f"R2: detail inútil: {detail!r}"
        raw = [value for value in RAW_ENUM_VALUES if value in detail]
        assert not raw, f"R2: detail con valores de enum crudos {raw}: {detail}"

    def snapshot(self):
        with self.Session() as db:
            return database_snapshot(db)

    # --- Lecturas de la base para elegir acciones y calcular lo esperado -----------------------------------------

    def status(self) -> TournamentStatus:
        with self.Session() as db:
            return db.get(Tournament, self.tournament_id).status

    def tournament_url(self, action=""):
        return f"/api/v1/tournaments/{self.tournament_id}{action}"

    def category_ids(self) -> list[int]:
        with self.Session() as db:
            return list(db.scalars(select(Category.id).where(Category.tournament_id == self.tournament_id).order_by(Category.id)))

    def registration_ids(self) -> list[int]:
        with self.Session() as db:
            return list(
                db.scalars(
                    select(Registration.id).join(Category).where(Category.tournament_id == self.tournament_id).order_by(Registration.id)
                )
            )

    def match_ids(self) -> list[int]:
        with self.Session() as db:
            return list(
                db.scalars(
                    select(Match.id).join(Bracket).join(Category).where(Category.tournament_id == self.tournament_id).order_by(Match.id)
                )
            )

    def pick_category(self, data) -> int:
        ids = self.category_ids()
        hot = [c for c in self.hot_categories if c in ids]
        if not hot:
            with self.Session() as db:
                festival = [c.id for c in db.scalars(select(Category).where(Category.id.in_(ids))) if c.is_festival]
            hot = festival[:1] + data.draw(st.lists(st.sampled_from(ids), min_size=3, max_size=3, unique=True))
            self.hot_categories = hot
        return data.draw(st.sampled_from(ids) if data.draw(st.integers(0, 9)) == 0 else st.sampled_from(hot))

    def pick(self, data, ids: list[int]) -> int:
        """Un id existente, o (a veces) uno que no existe."""
        if not ids or data.draw(st.integers(0, 19)) == 0:
            return MISSING_ID
        return data.draw(st.sampled_from(ids))

    # --- Preparación ---------------------------------------------------------------------------------------------

    @initialize(
        data=st.data(),
        stage=st.sampled_from([TournamentStatus.DRAFT, OPEN, OPEN, TournamentStatus.WEIGH_IN, TournamentStatus.IN_PROGRESS]),
        athletes=st.integers(0, 10),
    )
    def create_tournament(self, data, stage, athletes):
        """Un torneo con atletas ya inscritos, que arranca en un estado al azar: si siempre empezara en `draft`, casi
        ninguna secuencia llegaría al pesaje ni a los combates."""
        for name in ("Dojang Central", "Club Tigres"):
            self.club_ids.append(self.request("POST", "/api/v1/clubs", {201}, json={"name": name}).json()["id"])
        tournament = self.request(
            "POST", "/api/v1/tournaments", {201}, json={"name": "Copa Caos", "date": "2026-11-15", "location": "Cochabamba"}
        ).json()
        self.tournament_id = tournament["id"]
        if stage == TournamentStatus.DRAFT:
            return
        self.advance_lifecycle()
        for _ in range(athletes):
            self.create_athlete(data, fits=True)
        for athlete_id in self.athlete_ids:
            self.register_in_eligible_category(athlete_id)
        while self.status() != stage:
            self.advance_lifecycle()

    @rule()
    def advance_lifecycle(self):
        """El paso legal siguiente del ciclo (con lo que haga falta antes), para que el caos llegue a todos los estados."""
        status = self.status()
        if status == TournamentStatus.DRAFT:
            with self.Session() as db:
                day = db.get(Tournament, self.tournament_id).date
            # La fecha límite tiene que ser futura y caer antes del día del torneo (en UTC). Si el caos movió el torneo
            # a una fecha en la que no cabe ninguna, no se puede abrir: no es un error de la API.
            day_before = datetime.combine(day - timedelta(days=1), time(12), tzinfo=timezone.utc)
            deadline = min(self.clock.now + timedelta(days=30), day_before)
            if deadline <= self.clock.now:
                return
            self.request("PATCH", self.tournament_url(), {200}, json={"registration_deadline": deadline.isoformat()})
            self.request("POST", self.tournament_url("/open-registration"), {200})
        elif status == OPEN:
            self.request("POST", self.tournament_url("/close-registration"), {200})
        elif status == TournamentStatus.WEIGH_IN:
            self.weigh_everyone()
            self.request("POST", self.tournament_url("/start"), {200})
        elif status == TournamentStatus.IN_PROGRESS:
            while self.finish_ready_matches():
                pass
            self.request("POST", self.tournament_url("/finish"), {200})

    def register_in_eligible_category(self, athlete_id):
        eligible = self.request(
            "GET", f"/api/v1/athletes/{athlete_id}/eligible-categories", {200}, params={"tournament_id": self.tournament_id}
        ).json()
        if eligible:
            self.request("POST", "/api/v1/registrations", {201}, json={"athlete_id": athlete_id, "category_id": eligible[0]["id"]})

    # --- Atletas e inscripciones ---------------------------------------------------------------------------------

    @rule(data=st.data())
    def create_athlete(self, data, fits=None):
        category_id = self.pick_category(data)
        if fits is None:
            fits = data.draw(st.sampled_from([True, True, True, False]))
        with self.Session() as db:
            payload = athlete_payload(data, db.get(Category, category_id), fits)
        self.athletes_created += 1
        payload |= {
            "name": f"Atleta {self.athletes_created}",
            "club_id": data.draw(st.sampled_from(self.club_ids)),
            "ci": data.draw(st.sampled_from([None, None, None, "1234567"])),
        }
        response = self.request("POST", "/api/v1/athletes", {201, 409}, json=payload)
        if response.status_code == 201:
            self.athlete_ids.append(response.json()["id"])

    @precondition(lambda self: self.athlete_ids)
    @rule(data=st.data())
    def register(self, data):
        athlete_id = data.draw(st.sampled_from(self.athlete_ids))
        eligible = self.request(
            "GET", f"/api/v1/athletes/{athlete_id}/eligible-categories", {200}, params={"tournament_id": self.tournament_id}
        ).json()
        if eligible and data.draw(st.integers(0, 3)):
            category_id = eligible[0]["id"]
        else:
            category_id = self.pick_category(data)
        with self.Session() as db:
            athlete = db.get(Athlete, athlete_id)
            fits = athlete_fits(athlete, db.get(Category, category_id))
            already = db.scalar(
                select(Registration.id)
                .join(Category)
                .where(Registration.athlete_id == athlete_id, Category.tournament_id == self.tournament_id)
            )
            status = db.get(Tournament, self.tournament_id).status
        if status not in ADMIN_CORRECTS:
            expected = {409}
        elif fits and not already:
            expected = {201}
        else:
            expected = {409, 422}
        self.request("POST", "/api/v1/registrations", expected, json={"athlete_id": athlete_id, "category_id": category_id})

    @rule(data=st.data())
    def delete_registration(self, data):
        registration_id = self.pick(data, self.registration_ids())
        if registration_id == MISSING_ID:
            expected = {404}
        else:
            expected = {204} if self.status() in ADMIN_CORRECTS else {409}
        self.request("DELETE", f"/api/v1/registrations/{registration_id}", expected)

    @precondition(lambda self: self.athlete_ids)
    @rule(data=st.data())
    def edit_athlete(self, data):
        athlete_id = data.draw(st.sampled_from(self.athlete_ids))
        with self.Session() as db:
            athlete = db.get(Athlete, athlete_id)
            field = data.draw(st.sampled_from(["weight_kg", "grade", "birth_date", "gender", "club_id"]))
            if field == "weight_kg":
                change = data.draw(st.sampled_from([-5, -1, -0.1, 0.1, 1, 5]))
                value = max(round(athlete.weight_kg + change, 1), 10)
            elif field == "grade":
                value = data.draw(st.sampled_from(GRADES))
            elif field == "birth_date":
                shift = data.draw(st.sampled_from([-3, -1, 1, 3]))
                value = athlete.birth_date.replace(year=athlete.birth_date.year + shift, day=min(athlete.birth_date.day, 28)).isoformat()
            elif field == "gender":
                value = "female" if athlete.gender.value == "male" else "male"
            else:
                value = data.draw(st.sampled_from(self.club_ids))
        confirm = data.draw(st.booleans())
        status = self.status()
        if status == TournamentStatus.FINISHED or status == TournamentStatus.DRAFT or (status in ADMIN_CORRECTS and confirm):
            expected = {200}
        else:
            expected = {200, 409}
        self.request(
            "PATCH", f"/api/v1/athletes/{athlete_id}", expected, json={field: value}, params={"confirm_withdrawal": confirm}
        )

    # --- Torneo: fechas, estructura y ciclo de vida --------------------------------------------------------------

    @rule(days=st.sampled_from([-400, -366, -365, -30, -1, 1, 30, 365, 366, 400]))
    def move_tournament_date(self, days):
        with self.Session() as db:
            current = db.get(Tournament, self.tournament_id).date
        new_date = current + timedelta(days=days)
        other_year_with_registrations = new_date.year != current.year and self.registration_ids()
        self.request(
            "PATCH", self.tournament_url(), {409} if other_year_with_registrations else {200, 422}, json={"date": new_date.isoformat()}
        )

    @rule(data=st.data())
    def move_deadline(self, data):
        now = self.clock.now
        with self.Session() as db:
            day = db.get(Tournament, self.tournament_id).date
        choice = data.draw(st.sampled_from(["future", "future", "past", "null", "on_day"]))
        if choice == "future":
            value = (now + timedelta(days=data.draw(st.integers(1, 60)), seconds=1)).isoformat()
        elif choice == "past":
            value = (now - timedelta(hours=1)).isoformat()
        elif choice == "null":
            value = None
        else:
            value = f"{day.isoformat()}T12:00:00+00:00"
        allowed_now = self.status() in (TournamentStatus.DRAFT, OPEN)
        self.request("PATCH", self.tournament_url(), {200, 422} if allowed_now else {409}, json={"registration_deadline": value})

    @rule(data=st.data())
    def edit_category_structure(self, data):
        structure = self.request("GET", self.tournament_url("/category-structure"), {200}).json()
        payload = structure_payload(data, structure)
        validate_only = data.draw(st.booleans())
        before = self.snapshot() if validate_only else None
        expected = {200, 422} if self.status() == TournamentStatus.DRAFT else {409}
        response = self.request(
            "PUT", self.tournament_url("/category-structure"), expected, json=payload, params={"validate_only": validate_only}
        )
        if validate_only and response.status_code == 200:
            assert self.snapshot() == before, "validate_only=true guardó cambios"

    @rule(action=st.sampled_from(["open-registration", "close-registration", "start", "finish"]))
    def lifecycle_action(self, action):
        with self.Session() as db:
            tournament = db.get(Tournament, self.tournament_id)
            status = tournament.status
            deadline_in_future = (
                tournament.registration_deadline is not None
                and tournament.registration_deadline > self.clock.now.replace(tzinfo=None)
            )
            matches_to_play = db.scalar(
                select(Match.id)
                .join(Bracket)
                .join(Category)
                .where(Category.tournament_id == self.tournament_id, Match.status.not_in(MATCH_STATUSES_WITHOUT_PENDING))
            )
        legal = {
            "open-registration": status == TournamentStatus.DRAFT and deadline_in_future,
            "close-registration": status == OPEN,
            "start": status == TournamentStatus.WEIGH_IN,
            "finish": status == TournamentStatus.IN_PROGRESS and matches_to_play is None,
        }[action]
        self.request("POST", self.tournament_url(f"/{action}"), {200} if legal else {409})

    @rule(step=st.sampled_from(["deadline", "just_before_deadline", "hour", "day", "year"]))
    def advance_clock(self, step):
        with self.Session() as db:
            deadline = db.get(Tournament, self.tournament_id).registration_deadline
        if step in ("deadline", "just_before_deadline") and deadline is not None:
            target = deadline.replace(tzinfo=timezone.utc) - timedelta(seconds=1 if step == "just_before_deadline" else 0)
        else:
            target = self.clock.now + {"hour": timedelta(hours=1), "day": timedelta(days=1), "year": timedelta(days=366)}.get(
                step, timedelta(minutes=1)
            )
        if target > self.clock.now:  # el reloj nunca retrocede
            self.clock.set(target)
            note(f"reloj -> {target.isoformat()}")

    # --- Pesaje ---------------------------------------------------------------------------------------------------

    @rule(data=st.data(), action=st.sampled_from(["weigh_fit", "weigh_unfit", "second-weigh-in", "disqualify", "clear"]))
    def weigh_in_action(self, data, action):
        registration_id = self.pick(data, self.registration_ids())
        url = f"/api/v1/registrations/{registration_id}"
        if registration_id == MISSING_ID:
            expected, weigh_in_status, category = {404}, None, None
        else:
            with self.Session() as db:
                registration = db.get(Registration, registration_id)
                weigh_in_status, category = registration.weigh_in_status, registration.category
                is_festival = category.is_festival
                fit_weight, unfit_weight = weights_for(category)
            allowed = {
                "weigh_fit": (WeighInStatus.PENDING, WeighInStatus.SECOND_ALLOWED),
                "weigh_unfit": (WeighInStatus.PENDING, WeighInStatus.SECOND_ALLOWED),
                "second-weigh-in": (WeighInStatus.FAILED_FIRST,),
                "disqualify": (WeighInStatus.FAILED_FIRST,),
                "clear": tuple(WeighInStatus),
            }[action]
            legal = self.status() == TournamentStatus.WEIGH_IN and not is_festival and weigh_in_status in allowed
            expected = {200} if legal else {409}
        if action in ("weigh_fit", "weigh_unfit"):
            weight = 50.0 if category is None else (fit_weight if action == "weigh_fit" else unfit_weight)
            response = self.request("POST", f"{url}/weigh-in", expected, json={"weight_kg": weight})
        elif action == "clear":
            response = self.request("DELETE", f"{url}/weigh-in", expected)
        else:
            response = self.request("POST", f"{url}/{action}", expected)
        if response.status_code == 200 and action in ("weigh_fit", "weigh_unfit"):
            if action == "weigh_fit":
                result = WeighInStatus.CLEARED
            else:
                result = WeighInStatus.FAILED_FIRST if weigh_in_status == WeighInStatus.PENDING else WeighInStatus.DISQUALIFIED
            assert response.json()["weigh_in_status"] == result.value

    @rule()
    def weigh_everyone(self):
        """El camino feliz del pesaje, para que las secuencias lleguen a llaves con habilitados."""
        if self.status() != TournamentStatus.WEIGH_IN:
            return
        with self.Session() as db:
            pending = [
                (r.id, weights_for(r.category)[0])
                for r in db.scalars(
                    select(Registration).join(Category).where(
                        Category.tournament_id == self.tournament_id, Registration.weigh_in_status == WeighInStatus.PENDING
                    )
                )
            ]
        for registration_id, weight in pending:
            self.request("POST", f"/api/v1/registrations/{registration_id}/weigh-in", {200}, json={"weight_kg": weight})

    # --- Combates ---------------------------------------------------------------------------------------------------

    @rule(data=st.data())
    def score_round(self, data):
        match_id = self.pick(data, self.match_ids())
        right_number = data.draw(st.integers(0, 4)) > 0
        tie = data.draw(st.integers(0, 9)) == 0
        red, blue = (7, 7) if tie else data.draw(st.sampled_from([(10, 3), (2, 9)]))
        if match_id == MISSING_ID:
            round_number, expected = 1, {404}
        else:
            with self.Session() as db:
                match = db.get(Match, match_id)
                next_round = len(db.scalars(select(RoundScore.id).where(RoundScore.match_id == match_id)).all()) + 1
                round_number = next_round if right_number else data.draw(st.integers(1, 4))
                expected = {expected_round_status(match, round_number, next_round, tie, self.status())}
        self.request(
            "POST", f"/api/v1/matches/{match_id}/rounds", expected,
            json={"round_number": round_number, "red_points": red, "blue_points": blue},
        )

    @rule(data=st.data(), who=st.sampled_from(["red", "blue", "stranger"]))
    def forfeit(self, data, who):
        match_id = self.pick(data, self.match_ids())
        if match_id == MISSING_ID:
            athlete_id, expected = 1, {404}
        else:
            with self.Session() as db:
                match = db.get(Match, match_id)
                athlete_id = {"red": match.athlete_red_id, "blue": match.athlete_blue_id}.get(who) or MISSING_ID
                expected = {expected_forfeit_status(match, athlete_id, self.status())}
        self.request("POST", f"/api/v1/matches/{match_id}/forfeit", expected, json={"athlete_id": athlete_id})

    @rule(data=st.data())
    def undo_forfeit(self, data):
        with self.Session() as db:
            forfeited = list(
                db.scalars(
                    select(Match.id).join(Bracket).where(
                        Bracket.tournament_id == self.tournament_id, Match.forfeited_athlete_id.is_not(None)
                    )
                )
            )
        match_id = self.pick(data, forfeited or self.match_ids())
        if match_id == MISSING_ID:
            expected = {404}
        else:
            with self.Session() as db:
                match = db.get(Match, match_id)
                next_match = db.get(Match, match.next_match_id) if match.next_match_id else None
                undoable = (
                    match.status in (MatchStatus.WALKOVER, MatchStatus.FINISHED)
                    and match.forfeited_athlete_id is not None
                    and (next_match is None or (next_match.status == MatchStatus.PENDING and not next_match.round_scores))
                )
            expected = {200} if self.status() == TournamentStatus.IN_PROGRESS and undoable else {409}
        self.request("DELETE", f"/api/v1/matches/{match_id}/forfeit", expected)

    @rule()
    def play_ready_matches(self):
        self.finish_ready_matches()

    def finish_ready_matches(self) -> bool:
        """Termina los combates listos (gana el rojo los rounds que le falten), para que las secuencias lleguen a
        `finish`. Devuelve si jugó alguno: terminar una ronda puede dejar lista la siguiente."""
        if self.status() != TournamentStatus.IN_PROGRESS:
            return False
        with self.Session() as db:
            ready = []
            for match in db.scalars(
                select(Match).join(Bracket).join(Category).where(
                    Category.tournament_id == self.tournament_id,
                    Match.status == MatchStatus.PENDING,
                    Match.athlete_red_id.is_not(None),
                    Match.athlete_blue_id.is_not(None),
                )
            ):
                winners = [r.round_winner_id for r in db.scalars(select(RoundScore).where(RoundScore.match_id == match.id))]
                missing = match.bracket.category.rounds_to_win - winners.count(match.athlete_red_id)
                ready.append((match.id, len(winners), missing))
        for match_id, played, missing in ready:
            for n in range(played + 1, played + missing + 1):
                self.request(
                    "POST", f"/api/v1/matches/{match_id}/rounds", {201}, json={"round_number": n, "red_points": 5, "blue_points": 1}
                )
        return bool(ready)

    # --- Desorden genérico ------------------------------------------------------------------------------------------

    @precondition(lambda self: self.last_request is not None)
    @rule()
    def repeat_last_request(self):
        method, url, kwargs = self.last_request
        self.request(method, url, **kwargs)

    @rule(data=st.data())
    def read_as_public(self, data):
        draft = self.status() == TournamentStatus.DRAFT
        self.request("GET", self.tournament_url(), {404} if draft else {200}, anonymous=True)
        self.request("GET", "/api/v1/categories", {200}, anonymous=True, params={"tournament_id": self.tournament_id})
        category_id = self.pick_category(data)
        self.request("GET", f"/api/v1/categories/{category_id}/registrants", {404} if draft else {200, 403}, anonymous=True)
        self.request("GET", f"/api/v1/categories/{category_id}/bracket", {404} if draft else {200, 404}, anonymous=True)
        match_ids = self.match_ids()
        if match_ids:
            self.request("GET", f"/api/v1/matches/{data.draw(st.sampled_from(match_ids))}", {200}, anonymous=True)
        started = self.status() in (TournamentStatus.IN_PROGRESS, TournamentStatus.FINISHED)
        for results in ("/podiums", "/ranking"):
            self.request("GET", self.tournament_url(results), {200} if started else {404, 409}, anonymous=True)

    # --- Invariantes ------------------------------------------------------------------------------------------------

    @invariant()
    def database_is_consistent(self):
        if self.tournament_id is None:
            return
        with self.Session() as db:
            violations = find_violations(db)
            status = db.get(Tournament, self.tournament_id).status
            results = (
                db.execute(select(Match.__table__).order_by(Match.id)).all(),
                db.execute(select(RoundScore.__table__).order_by(RoundScore.id)).all(),
            )
        assert not violations, "\n".join(violations)
        regression = lifecycle_regression(self.highest_status, status)
        assert regression is None, regression
        self.highest_status = status
        if status == TournamentStatus.FINISHED:
            if self.finished_results is None:
                self.finished_results = results
            assert results == self.finished_results, "los resultados cambiaron con el torneo finalizado"


def expected_round_status(match: Match, round_number: int, next_round: int, tie: bool, status: TournamentStatus) -> int:
    """El código que corresponde, en el mismo orden en que la API revisa (`create_round_score` y `record_round`)."""
    if status != TournamentStatus.IN_PROGRESS:
        return 409
    if match.status == MatchStatus.FINISHED or match.status in WITHOUT_FIGHT:
        return 409
    if match.athlete_red_id is None or match.athlete_blue_id is None:
        return 400
    if round_number != next_round:
        return 409
    return 422 if tie else 201


def expected_forfeit_status(match: Match, athlete_id: int, status: TournamentStatus) -> int:
    """En el mismo orden que `forfeit_match` y `record_forfeit`."""
    if status != TournamentStatus.IN_PROGRESS:
        return 409
    if match.status != MatchStatus.PENDING or match.athlete_red_id is None or match.athlete_blue_id is None:
        return 409
    return 200 if athlete_id in (match.athlete_red_id, match.athlete_blue_id) else 422


def weights_for(category: Category) -> tuple[float, float]:
    """Un peso que entra en la categoría y uno que no (Festival no tiene límites: el que no entra también entra)."""
    low, high = category.min_weight, category.max_weight
    fit = high if high is not None else (low if low is not None else 30.0)
    if high is not None:
        unfit = round(high + 0.1, 1)
    elif low is not None:
        unfit = round(low - 0.1, 1)
    else:
        unfit = fit
    return fit, unfit


def athlete_payload(data, category: Category, fits: bool) -> dict:
    year = category.tournament.date.year
    max_age = category.max_age if category.max_age is not None else category.min_age + 15
    age = data.draw(st.integers(max(category.min_age, 4), max(max_age, 4)))
    birth_date = date(year - age, data.draw(st.integers(1, 12)), data.draw(st.integers(1, 28)))
    low = category.min_weight if category.min_weight is not None else max((category.max_weight or 30) - 8, 15)
    high = category.max_weight if category.max_weight is not None else low + 20
    weight = data.draw(st.integers(int(round(low * 10)), int(round(high * 10)))) / 10
    if category.grade_group is not None:
        groups = category.tournament.grade_groups
        first, last = grade_range(groups, groups.index(category.grade_group))
        grade = data.draw(st.sampled_from(GRADES[GRADES.index(first) : GRADES.index(last) + 1]))
    else:
        grade = data.draw(st.sampled_from(GRADES))
    gender = category.gender.value
    if not fits:
        how = data.draw(st.sampled_from(["weight", "gender"]))
        if how == "gender":
            gender = "female" if gender == "male" else "male"
        else:
            weight = round(weight + data.draw(st.sampled_from([-6, 6])), 1)
    return {
        "birth_date": birth_date.isoformat(),
        "gender": gender,
        "grade": grade,
        "weight_kg": max(weight, 10),
    }


def structure_payload(data, structure: dict) -> dict:
    """La estructura actual como `PUT`, con un cambio al azar (a veces ninguno, a veces uno inválido)."""
    groups = [{"id": g["id"], "name": g["name"], "from_grade": g["from_grade"]} for g in structure["grade_groups"]]
    divisions = [
        {"id": d["id"], "name": d["name"], "from_age": d["from_age"], "weight_limits": d["weight_limits"]}
        for d in structure["age_divisions"]
        if d["has_weight_divisions"]
    ]
    change = data.draw(
        st.sampled_from(["none", "drop_weight", "add_weight", "drop_group", "new_group", "shift_age", "drop_division", "unsorted"])
    )
    division = data.draw(st.sampled_from(divisions)) if divisions else None
    gender = data.draw(st.sampled_from(["male", "female"]))
    if change == "drop_weight" and division and division["weight_limits"][gender]:
        division["weight_limits"][gender] = division["weight_limits"][gender][:-1]
    elif change == "add_weight" and division:
        limits = division["weight_limits"][gender]
        division["weight_limits"][gender] = limits + [(limits[-1] if limits else 20) + 5]
    elif change == "drop_group" and len(groups) > 1:
        groups.pop(data.draw(st.integers(0, len(groups) - 2)))
        groups[0]["from_grade"] = "kup_10"
    elif change == "new_group":
        groups.insert(1, {"name": f"Grupo {len(groups)}", "from_grade": data.draw(st.sampled_from(GRADES[1:]))})
    elif change == "shift_age" and division:
        division["from_age"] += data.draw(st.sampled_from([-1, 1]))
    elif change == "drop_division" and len(divisions) > 1:
        divisions.remove(division)
    elif change == "unsorted" and division and len(division["weight_limits"][gender]) > 1:
        division["weight_limits"][gender] = list(reversed(division["weight_limits"][gender]))
    note(f"estructura: {change}")
    return {"grade_groups": groups, "age_divisions": divisions}


def test_chaotic_organizer(clock, monkeypatch):
    monkeypatch.setattr(brackets, "random", SeededBracketRandom)
    REACHED.clear()
    run_state_machine_as_test(type("ChaoticOrganizer", (ChaosMachine,), {"clock": clock}))
    print(f"\nEstado más avanzado por ejemplo: {dict(REACHED)}")
