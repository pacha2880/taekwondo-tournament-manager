import json
import random
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
API_URLS = {
    "local": "http://localhost:8000",
    "dev": "https://taekwondo-tournament-manager-dev.onrender.com",
    "prod": "https://taekwondo-tournament-manager.onrender.com",
}
RENDER_FREE_PLAN_COLD_START_TIMEOUT_SECONDS = 90

CLUB_NAMES = ["Dojang Prueba Norte", "Dojang Prueba Sur", "Dojang Prueba Este"]
MALE_NAMES = ["Mateo", "Santiago", "Diego", "Luis", "Carlos", "Andrés", "Bruno", "Marcelo", "Sebastián", "Joaquín", "Rodrigo", "Gabriel"]
FEMALE_NAMES = ["Valentina", "Camila", "Sofía", "Lucía", "Daniela", "Fernanda", "Paola", "Andrea", "Mariana", "Isabella", "Carla", "Gabriela"]
SURNAMES = ["Quispe", "Mamani", "Flores", "Condori", "Rojas", "Vargas", "Gutiérrez", "Choque", "Pérez", "Fernández", "Torrico", "Salazar", "Arce", "Cabrera", "Villarroel", "Rivera"]
BEGINNERS = [f"kup_{n}" for n in range(10, 5, -1)]
ADVANCED = ["kup_1", "dan"]

FESTIVAL = "Festival"
CADETE_WITHOUT_CI_RATE = 0.3
CI_WITH_COMPLEMENT_RATE = 0.1


@dataclass(frozen=True)
class PlayWholeBracket:
    pass


@dataclass(frozen=True)
class FinishRoundsUpTo:
    last_round: int


@dataclass(frozen=True)
class FinishSomeReadyMatches:
    round_number: int
    matches: int


@dataclass(frozen=True)
class LeaveSomeReadyMatchesHalfPlayed:
    round_number: int
    matches: int
    rounds_recorded: int


BracketStep = PlayWholeBracket | FinishRoundsUpTo | FinishSomeReadyMatches | LeaveSomeReadyMatchesHalfPlayed


class CategorySpec(NamedTuple):
    gender: str
    expected_division_label: str
    grades: list[str]
    ages_in_tournament_year: tuple[int, int]
    weights_kg: tuple[float, float]
    athletes: int
    registered: int
    plan: list[BracketStep]


IN_PROGRESS_SPECS = [
    CategorySpec("male", "Cadete 41.1–45 kg", BEGINNERS, (12, 14), (41.1, 45), athletes=7, registered=7, plan=[PlayWholeBracket()]),
    CategorySpec("male", "Cadete 49.1–53 kg", BEGINNERS, (12, 14), (49.1, 53), athletes=6, registered=6, plan=[PlayWholeBracket()]),
    CategorySpec(
        "female", "Cadete 37.1–41 kg", BEGINNERS, (12, 14), (37.1, 41), athletes=5, registered=5,
        plan=[FinishRoundsUpTo(1), LeaveSomeReadyMatchesHalfPlayed(round_number=2, matches=1, rounds_recorded=1)],
    ),
    CategorySpec(
        "male", "Junior 55.1–63 kg", BEGINNERS, (15, 17), (55.1, 63), athletes=10, registered=10,
        plan=[
            FinishRoundsUpTo(1),
            FinishSomeReadyMatches(round_number=2, matches=2),
            LeaveSomeReadyMatchesHalfPlayed(round_number=2, matches=1, rounds_recorded=2),
        ],
    ),
    CategorySpec(
        "female", "Junior 49.1–55 kg", BEGINNERS, (15, 17), (49.1, 55), athletes=6, registered=6,
        plan=[
            FinishSomeReadyMatches(round_number=1, matches=1),
            LeaveSomeReadyMatchesHalfPlayed(round_number=1, matches=1, rounds_recorded=1),
        ],
    ),
    CategorySpec(
        "male", "Mayores 58.1–68 kg", ADVANCED, (18, 29), (58.1, 68), athletes=8, registered=8,
        plan=[
            FinishRoundsUpTo(1),
            FinishSomeReadyMatches(round_number=2, matches=1),
            LeaveSomeReadyMatchesHalfPlayed(round_number=2, matches=1, rounds_recorded=1),
        ],
    ),
    CategorySpec("female", "Mayores 49.1–57 kg", ADVANCED, (18, 29), (49.1, 57), athletes=8, registered=5, plan=[]),
    CategorySpec("male", "Cadete 37.1–41 kg", BEGINNERS, (12, 14), (37.1, 41), athletes=1, registered=1, plan=[]),
    CategorySpec("female", "Junior 55.1–63 kg", BEGINNERS, (15, 17), (55.1, 63), athletes=1, registered=1, plan=[]),
]
FINISHED_SPECS = [
    CategorySpec("male", "Cadete 41.1–45 kg", BEGINNERS, (12, 14), (41.1, 45), athletes=3, registered=3, plan=[PlayWholeBracket()]),
    CategorySpec("female", "Cadete 37.1–41 kg", BEGINNERS, (12, 14), (37.1, 41), athletes=4, registered=4, plan=[PlayWholeBracket()]),
    CategorySpec("female", "Junior 49.1–55 kg", BEGINNERS, (15, 17), (49.1, 55), athletes=5, registered=5, plan=[PlayWholeBracket()]),
    CategorySpec("male", "Mayores 58.1–68 kg", ADVANCED, (18, 29), (58.1, 68), athletes=8, registered=8, plan=[PlayWholeBracket()]),
    CategorySpec("female", "Mayores 49.1–57 kg", ADVANCED, (18, 29), (49.1, 57), athletes=1, registered=1, plan=[]),
]
WEIGH_IN_SPECS = [
    CategorySpec("male", "Cadete 49.1–53 kg", BEGINNERS, (12, 14), (49.1, 53), athletes=5, registered=5, plan=[]),
    CategorySpec("female", "Cadete 37.1–41 kg", BEGINNERS, (12, 14), (37.1, 41), athletes=1, registered=1, plan=[]),
    CategorySpec("female", "Junior 49.1–55 kg", BEGINNERS, (15, 17), (49.1, 55), athletes=4, registered=4, plan=[]),
    CategorySpec("male", "Mayores 58.1–68 kg", ADVANCED, (18, 29), (58.1, 68), athletes=3, registered=3, plan=[]),
    CategorySpec("male", FESTIVAL, BEGINNERS, (5, 9), (20, 35), athletes=4, registered=4, plan=[]),
    CategorySpec("female", FESTIVAL, BEGINNERS, (5, 9), (20, 35), athletes=2, registered=2, plan=[]),
]
REGISTRATION_OPEN_SPECS = [
    CategorySpec("male", "Cadete 41.1–45 kg", BEGINNERS, (12, 14), (41.1, 45), athletes=6, registered=6, plan=[]),
    CategorySpec("female", "Cadete 37.1–41 kg", BEGINNERS, (12, 14), (37.1, 41), athletes=4, registered=4, plan=[]),
    CategorySpec("male", "Junior 55.1–63 kg", BEGINNERS, (15, 17), (55.1, 63), athletes=6, registered=5, plan=[]),
    CategorySpec("female", "Mayores 49.1–57 kg", ADVANCED, (18, 29), (49.1, 57), athletes=1, registered=1, plan=[]),
    CategorySpec("male", FESTIVAL, BEGINNERS, (5, 9), (20, 35), athletes=4, registered=4, plan=[]),
    CategorySpec("female", FESTIVAL, BEGINNERS, (5, 9), (20, 35), athletes=3, registered=3, plan=[]),
]

WEIGHED_BY_DEFAULT = "cleared"
WEIGH_IN_STAGE_FIRST_OUTCOMES = ["pending", "failed_first", "second_allowed", "disqualified", "cleared_in_second_weigh_in"]
PLAYED_TOURNAMENT_FIRST_OUTCOMES = ["disqualified", "pending"]
FAILED_WEIGHT_OVER_CATEGORY_MAX_KG = 0.6

STAGES = ["draft", "registration_open", "weigh_in", "in_progress", "finished"]


@dataclass(frozen=True)
class DemoTournament:
    name: str
    location: str
    stage: str
    days_until_tournament: int
    days_until_registration_deadline: int
    rng_seed: int
    specs: list[CategorySpec]
    summary: str


TOURNAMENTS = [
    DemoTournament(
        name="Copa de Prueba (en preparación)", location="La Paz, Bolivia", stage="draft",
        days_until_tournament=120, days_until_registration_deadline=90, rng_seed=1, specs=[],
        summary="estructura retocada, fecha límite fijada, sin inscritos",
    ),
    DemoTournament(
        name="Copa de Prueba (inscripciones abiertas)", location="Santa Cruz, Bolivia", stage="registration_open",
        days_until_tournament=386, days_until_registration_deadline=365, rng_seed=2, specs=REGISTRATION_OPEN_SPECS,
        summary="6 categorías, 23 inscritos (una con 1, dos de Festival sin CI) y 1 atleta sin inscribir",
    ),
    DemoTournament(
        name="Copa de Prueba (pesaje)", location="Sucre, Bolivia", stage="weigh_in",
        days_until_tournament=14, days_until_registration_deadline=7, rng_seed=3, specs=WEIGH_IN_SPECS,
        summary="6 categorías, 19 inscritos (una con 1, dos de Festival sin CI), lista pública; pesaje: 1 sin pesar, "
        "1 no entró, 1 con segundo pesaje habilitado, 1 descalificado, 1 habilitado en el segundo y el resto habilitado",
    ),
    DemoTournament(
        name="Copa de Prueba (en curso)", location="Cochabamba, Bolivia", stage="in_progress",
        days_until_tournament=-11, days_until_registration_deadline=7, rng_seed=2026, specs=IN_PROGRESS_SPECS,
        summary="9 categorías, 49 inscritos, todos pesados salvo 1 descalificado y 1 que no se presentó (`walkover` en la "
        "llave): 2 llaves terminadas, 4 a medias y 1 sin empezar, y una llave de exhibición de 2 campeones sin pelea",
    ),
    DemoTournament(
        name="Copa de Prueba (finalizado)", location="Tarija, Bolivia", stage="finished",
        days_until_tournament=-60, days_until_registration_deadline=7, rng_seed=4, specs=FINISHED_SPECS,
        summary="5 categorías, 21 inscritos, todos pesados salvo, en la de 3, 1 descalificado y 1 que no se presentó "
        "(`no_contest` y `walkover`): 4 llaves terminadas (3, 4, 5 y 8 inscritos) y 1 categoría con 1 inscrito",
    ),
]


class DemoAthlete(NamedTuple):
    payload: dict
    club_name: str
    register: bool


class CategoryEntry(NamedTuple):
    label: str
    athletes: list[DemoAthlete]
    plan: list[BracketStep]


def athlete_goes_without_ci(division_label: str, rng: random.Random) -> bool:
    return division_label == FESTIVAL or (division_label.startswith("Cadete") and rng.random() < CADETE_WITHOUT_CI_RATE)


def new_unique_ci(rng: random.Random, used_cis: set[str]) -> str:
    ci = None
    while ci is None or ci in used_cis:
        ci = str(rng.randint(4_000_000, 9_000_000))
        if rng.random() < CI_WITH_COMPLEMENT_RATE:
            ci += "-1A"
    used_cis.add(ci)
    return ci


def build_category(spec: CategorySpec, rng: random.Random, used_cis: set[str], tournament_year: int) -> CategoryEntry:
    first_names = MALE_NAMES if spec.gender == "male" else FEMALE_NAMES
    youngest, oldest = spec.ages_in_tournament_year
    birth_years = (tournament_year - oldest, tournament_year - youngest)
    athletes = []
    for i in range(spec.athletes):
        ci = None if athlete_goes_without_ci(spec.expected_division_label, rng) else new_unique_ci(rng, used_cis)
        payload = {
            "name": f"{rng.choice(first_names)} {rng.choice(SURNAMES)} {rng.choice(SURNAMES)}",
            "ci": ci,
            "has_no_ci": ci is None,
            "birth_date": date(rng.randint(*birth_years), rng.randint(1, 12), rng.randint(1, 28)).isoformat(),
            "gender": spec.gender,
            "grade": rng.choice(spec.grades),
            "weight_kg": round(rng.uniform(*spec.weights_kg), 1),
        }
        athletes.append(DemoAthlete(payload=payload, club_name=rng.choice(CLUB_NAMES), register=i < spec.registered))
    return CategoryEntry(label=f"{spec.expected_division_label} ({spec.gender})", athletes=athletes, plan=spec.plan)


def call(base_url: str, method: str, path: str, token: str | None = None, body=None, form=None):
    headers = {}
    data = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
    request = urllib.request.Request(base_url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=RENDER_FREE_PLAN_COLD_START_TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        sys.exit(f"\nError {error.code} en {method} {path}: {detail}")
    except urllib.error.URLError as error:
        sys.exit(f"\nNo se pudo conectar con {base_url}: {error.reason}")


def structure_category_the_athlete_fits(api, tournament_id: int, athlete_id: int) -> int:
    eligible = api("GET", f"/api/v1/athletes/{athlete_id}/eligible-categories?tournament_id={tournament_id}")
    [category] = [c for c in eligible if c["discipline"] == "sparring"]
    return category["id"]


def load_category(api, tournament_id: int, club_ids: dict, entry: CategoryEntry) -> int:
    print(f"  {entry.label}: ", end="", flush=True)
    category_id = None
    for demo_athlete in entry.athletes:
        athlete = api("POST", "/api/v1/athletes", {**demo_athlete.payload, "club_id": club_ids[demo_athlete.club_name]})
        if category_id is None:
            category_id = structure_category_the_athlete_fits(api, tournament_id, athlete["id"])
        if demo_athlete.register:
            api("POST", "/api/v1/registrations", {"athlete_id": athlete["id"], "category_id": category_id})
        print(".", end="", flush=True)
    print()
    return category_id


def weigh_in_registrations(api, tournament_id: int, first_outcomes: list[str] = ()) -> None:
    registrations = api("GET", f"/api/v1/registrations?tournament_id={tournament_id}")
    requiring_weigh_in = [r for r in registrations if r["weigh_in_status"] != "not_required"]
    outcomes = [*first_outcomes, *[WEIGHED_BY_DEFAULT] * len(requiring_weigh_in)]
    for registration, outcome in zip(requiring_weigh_in, outcomes):
        path = f"/api/v1/registrations/{registration['id']}"
        declared = {"weight_kg": registration["athlete"]["weight_kg"]}
        if outcome == "pending":
            continue
        if outcome == WEIGHED_BY_DEFAULT:
            api("POST", f"{path}/weigh-in", declared)
            continue
        max_weight = registration["category"]["max_weight"]
        assert max_weight is not None, "Para forzar un pesaje fallido hace falta una categoría con peso máximo"
        api("POST", f"{path}/weigh-in", {"weight_kg": round(max_weight + FAILED_WEIGHT_OVER_CATEGORY_MAX_KG, 1)})
        if outcome == "disqualified":
            api("POST", f"{path}/disqualify")
        elif outcome in ("second_allowed", "cleared_in_second_weigh_in"):
            api("POST", f"{path}/second-weigh-in")
            if outcome == "cleared_in_second_weigh_in":
                api("POST", f"{path}/weigh-in", declared)


def ready_matches(api, category_id: int, round_number: int) -> list[dict]:
    matches = api("GET", f"/api/v1/categories/{category_id}/bracket")["matches"]
    return sorted(
        (
            m
            for m in matches
            if m["round_number"] == round_number
            and m["status"] == "pending"
            and m["athlete_red_id"]
            and m["athlete_blue_id"]
            and not m["round_scores"]
        ),
        key=lambda m: m["slot"],
    )


def total_rounds(api, category_id: int) -> int:
    return max(m["round_number"] for m in api("GET", f"/api/v1/categories/{category_id}/bracket")["matches"])


def record_rounds(api, rng: random.Random, match: dict, red_wins_round: list[bool]) -> None:
    for round_number, red_wins in enumerate(red_wins_round, start=1):
        winner_points = rng.randint(6, 14)
        loser_points = rng.randint(0, winner_points - 1)
        red, blue = (winner_points, loser_points) if red_wins else (loser_points, winner_points)
        api(
            "POST",
            f"/api/v1/matches/{match['id']}/rounds",
            {"round_number": round_number, "red_points": red, "blue_points": blue},
        )


def finish_match(api, rng: random.Random, match: dict) -> None:
    winner_is_red = rng.random() < 0.5
    sequence = rng.choice([[True, True], [True, False, True], [False, True, True]])
    record_rounds(api, rng, match, [winner_is_red == won for won in sequence])


def leave_half_played(api, rng: random.Random, match: dict, rounds: int) -> None:
    record_rounds(api, rng, match, [True, False][:rounds])


def finish_ready_matches_of_rounds(api, rng: random.Random, category_id: int, last_round: int) -> None:
    for round_number in range(1, last_round + 1):
        for match in ready_matches(api, category_id, round_number):
            finish_match(api, rng, match)


def play_drawn_bracket(api, rng: random.Random, category_id: int, plan: list[BracketStep]) -> None:
    for step in plan:
        match step:
            case PlayWholeBracket():
                finish_ready_matches_of_rounds(api, rng, category_id, total_rounds(api, category_id))
            case FinishRoundsUpTo(last_round=last_round):
                finish_ready_matches_of_rounds(api, rng, category_id, last_round)
            case FinishSomeReadyMatches(round_number=round_number, matches=count):
                for match in ready_matches(api, category_id, round_number)[:count]:
                    finish_match(api, rng, match)
            case LeaveSomeReadyMatchesHalfPlayed(round_number=round_number, matches=count, rounds_recorded=rounds):
                for match in ready_matches(api, category_id, round_number)[:count]:
                    leave_half_played(api, rng, match, rounds)


def retouch_structure(api, tournament_id: int) -> None:
    path = f"/api/v1/tournaments/{tournament_id}/category-structure"
    structure = api("GET", path)
    groups = [{k: g[k] for k in ("id", "name", "from_grade")} for g in structure["grade_groups"]]
    groups[0]["name"] = "Iniciación"
    divisions_after_festival = structure["age_divisions"][1:]
    divisions = [{k: d[k] for k in ("id", "name", "from_age", "weight_limits")} for d in divisions_after_festival]
    junior = next(d for d in divisions if d["name"] == "Junior")
    junior["weight_limits"]["male"] = [48, 55, 63, 68, 73]
    result = api("PUT", path, {"grade_groups": groups, "age_divisions": divisions})
    print(f"  Estructura retocada: {len(result['categories'])} categorías.")


def env_setting(env: str, name: str) -> str:
    key = name if env == "local" else f"{env.upper()}_{name}"
    value = dotenv_values(ENV_FILE).get(key)
    if not value:
        sys.exit(f"Falta {key} en {ENV_FILE} (ver .env.example).")
    return value


def date_registration_accepts(tournament_date: date, deadline: datetime) -> date:
    return max(tournament_date, deadline.date() + timedelta(days=1))


def seed(env: str) -> None:
    base_url = API_URLS[env]
    print(f"\nServicio: {base_url}")
    username = env_setting(env, "ADMIN_USERNAME")
    password = env_setting(env, "ADMIN_PASSWORD")

    print("Iniciando sesión (si el servicio estaba dormido, tarda hasta 1 minuto)...")
    token = call(base_url, "POST", "/api/v1/auth/login", form={"username": username, "password": password})["access_token"]

    def api(method: str, path: str, body=None):
        return call(base_url, method, path, token=token, body=body)

    existing = {t["name"] for t in api("GET", "/api/v1/tournaments")}
    for tournament in TOURNAMENTS:
        if tournament.name in existing:
            sys.exit(f"Ya existe «{tournament.name}»: no se hizo nada.")

    club_ids = {c["name"]: c["id"] for c in api("GET", "/api/v1/clubs")}
    for name in CLUB_NAMES:
        if name not in club_ids:
            club_ids[name] = api("POST", "/api/v1/clubs", {"name": name})["id"]

    used_cis = {a["ci"] for a in api("GET", "/api/v1/athletes") if a["ci"]}
    now = datetime.now(timezone.utc)
    for tournament in TOURNAMENTS:
        stage = STAGES.index(tournament.stage)
        tournament_date = now.date() + timedelta(days=tournament.days_until_tournament)
        deadline = now + timedelta(days=tournament.days_until_registration_deadline)
        provisional_date = date_registration_accepts(tournament_date, deadline)
        print(f"\n«{tournament.name}»")
        tournament_id = api(
            "POST",
            "/api/v1/tournaments",
            {"name": tournament.name, "date": provisional_date.isoformat(), "location": tournament.location},
        )["id"]
        api("PATCH", f"/api/v1/tournaments/{tournament_id}", {"registration_deadline": deadline.isoformat()})
        if tournament.stage == "draft":
            retouch_structure(api, tournament_id)
            continue

        api("POST", f"/api/v1/tournaments/{tournament_id}/open-registration")
        data_rng = random.Random(tournament.rng_seed)
        age_reference_year = provisional_date.year
        entries = [build_category(spec, data_rng, used_cis, age_reference_year) for spec in tournament.specs]
        category_ids = [load_category(api, tournament_id, club_ids, entry) for entry in entries]
        if stage == STAGES.index("registration_open"):
            continue

        api("POST", f"/api/v1/tournaments/{tournament_id}/close-registration")
        if provisional_date != tournament_date:
            api("PATCH", f"/api/v1/tournaments/{tournament_id}", {"date": tournament_date.isoformat()})
        if stage == STAGES.index("weigh_in"):
            weigh_in_registrations(api, tournament_id, WEIGH_IN_STAGE_FIRST_OUTCOMES)
            continue

        print("  Pesando a los inscritos, iniciando el torneo (sortea las llaves) y cargando resultados...")
        weigh_in_registrations(api, tournament_id, PLAYED_TOURNAMENT_FIRST_OUTCOMES)
        api("POST", f"/api/v1/tournaments/{tournament_id}/start")
        match_rng = random.Random(7)
        for category_id, entry in zip(category_ids, entries):
            play_drawn_bracket(api, match_rng, category_id, entry.plan)
        if stage == STAGES.index("in_progress"):
            champions = api("GET", f"/api/v1/tournaments/{tournament_id}/exhibition-candidates")
            if len(champions) >= 2:
                api("POST", f"/api/v1/tournaments/{tournament_id}/exhibition-brackets", {"athlete_ids": [c["id"] for c in champions]})
        if stage == STAGES.index("finished"):
            api("POST", f"/api/v1/tournaments/{tournament_id}/finish")

    print("\nListo:")
    for tournament in TOURNAMENTS:
        print(f"  {tournament.name}: {tournament.summary}.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in API_URLS:
        sys.exit(f"Uso: {sys.argv[0]} {{{','.join(API_URLS)}}}")
    if sys.argv[1] == "prod" and input("Vas a cargar datos de prueba en PRODUCCIÓN. Escribí prod para continuar: ") != "prod":
        sys.exit("Cancelado.")
    seed(sys.argv[1])
