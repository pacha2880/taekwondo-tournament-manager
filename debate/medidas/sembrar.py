import argparse
import os
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CLOSING_EMAILS_WATCHER", "off")
os.environ.setdefault("SECRET_KEY", "medida-local-solo-para-la-prueba-0123456789")

from fastapi.testclient import TestClient  # noqa: E402

from app.auth import create_access_token  # noqa: E402
from app.main import app  # noqa: E402

NAMES = ["Mateo", "Santiago", "Diego", "Valentina", "Camila", "Sofía", "Lucía", "Andrés", "Bruno", "Gabriel"]
SURNAMES = ["Quispe", "Mamani", "Flores", "Condori", "Rojas", "Vargas", "Choque", "Torrico", "Salazar", "Arce"]
AGES = [7, 8, 9, 10, 11, 12, 12, 13, 13, 14, 14, 15, 15, 16, 17, 18, 20, 23, 31]
GRADES = [f"kup_{n}" for n in range(10, 0, -1)] + ["dan"]
USUAL_WEIGHT_BY_AGE = {7: 24, 8: 27, 9: 30, 10: 33, 11: 37, 12: 42, 13: 47, 14: 52, 15: 56, 16: 59, 17: 62, 18: 65, 20: 66, 23: 68, 31: 72}


class Api:
    def __init__(self, client: TestClient):
        self.client = client

    def __call__(self, method: str, path: str, **kwargs):
        response = self.client.request(method, f"/api/v1{path}", **kwargs)
        assert response.status_code < 300, (method, path, response.status_code, response.text[:300])
        return response.json() if response.content else None


def create_athletes(api: Api, rng: random.Random, clubs: list[int], count: int, year: int) -> list[dict]:
    athletes = []
    for _ in range(count):
        age = rng.choice(AGES)
        body = {
            "name": f"{rng.choice(NAMES)} {rng.choice(SURNAMES)} {rng.choice(SURNAMES)}",
            "ci": str(rng.randint(10_000_000, 999_999_999)),
            "birth_date": date(year - age, rng.randint(1, 12), rng.randint(1, 28)).isoformat(),
            "gender": rng.choice(["male", "male", "female"]),
            "grade": rng.choice(GRADES),
            "weight_kg": round(max(18, rng.gauss(USUAL_WEIGHT_BY_AGE[age], 6)), 1),
            "club_id": rng.choice(clubs),
        }
        athletes.append(api("POST", "/athletes", json=body))
    return athletes


def register(api: Api, rng: random.Random, tournament_id: int, athletes: list[dict]) -> None:
    for athlete in athletes:
        fitting = api("GET", f"/athletes/{athlete['id']}/eligible-categories", params={"tournament_id": tournament_id})
        chosen = [c for c in fitting if c["discipline"] == "sparring"]
        chosen = [c for c in chosen if c["is_festival"]][:1] or chosen[:1]
        if rng.random() < 0.15:
            chosen += [c for c in fitting if c["discipline"] == "poomsae"][:1]
        for category in chosen:
            api("POST", "/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})


def play(api: Api, rng: random.Random, tournament_id: int, share: float) -> None:
    categories = api("GET", "/categories", params={"tournament_id": tournament_id})
    for category in categories:
        if not category["has_bracket"]:
            continue
        for round_number in range(1, 8):
            matches = api("GET", f"/categories/{category['id']}/bracket")["matches"]
            ready = [
                m for m in matches
                if m["round_number"] == round_number and m["status"] == "pending" and m["athlete_red_id"] and m["athlete_blue_id"]
            ]
            for match in ready:
                if rng.random() > share:
                    continue
                for number in (1, 2):
                    api("POST", f"/matches/{match['id']}/rounds", json={"round_number": number, "red_points": rng.randint(6, 14), "blue_points": rng.randint(0, 5)})


def poomsae(api: Api, rng: random.Random, tournament_id: int) -> None:
    used: dict[int, set] = {}
    for registration in api("GET", "/registrations", params={"tournament_id": tournament_id}):
        if registration["category"]["discipline"] != "poomsae":
            continue
        taken = used.setdefault(registration["category_id"], set())
        score = next(s for s in iter(lambda: round(rng.uniform(5, 9), 3), None) if s not in taken)
        taken.add(score)
        api("PUT", f"/registrations/{registration['id']}/poomsae-score", json={"score": score})


def tournament(api: Api, rng: random.Random, name: str, athletes: list[dict], stage: str, share: float) -> int:
    day = date.today() + timedelta(days=30)
    created = api("POST", "/tournaments", json={"name": name, "date": day.isoformat(), "location": "Cochabamba, Bolivia"})
    path = f"/tournaments/{created['id']}"
    deadline = (datetime.now(timezone.utc) + timedelta(days=20)).isoformat()
    api("PATCH", path, json={"registration_deadline": deadline, "matches_start_at": f"{day.isoformat()}T09:00:00-04:00"})
    for number in range(3, 5):
        api("POST", f"{path}/areas", json={"name": f"Área {number}", "color": "#FF8800"})
    api("POST", f"{path}/open-registration")
    register(api, rng, created["id"], athletes)
    if stage == "registration_open":
        return created["id"]
    api("POST", f"{path}/close-registration")
    for registration in api("GET", "/registrations", params={"tournament_id": created["id"]}):
        if registration["weigh_in_status"] == "pending" and rng.random() < 0.95:
            api("POST", f"/registrations/{registration['id']}/weigh-in", json={"weight_kg": registration["athlete"]["weight_kg"]})
    if stage == "weigh_in":
        return created["id"]
    api("POST", f"{path}/start")
    play(api, rng, created["id"], share)
    if stage == "finished":
        poomsae(api, rng, created["id"])
        api("POST", f"{path}/finish")
    return created["id"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inscritos", type=int, default=300)
    parser.add_argument("--anteriores", type=int, default=3)
    parser.add_argument("--semilla", type=int, default=2026)
    args = parser.parse_args()
    rng = random.Random(args.semilla)
    with TestClient(app) as client:
        client.headers["Authorization"] = f"Bearer {create_access_token('admin')}"
        api = Api(client)
        year = (date.today() + timedelta(days=30)).year
        clubs = [api("POST", "/clubs", json={"name": f"Dojang {n:02d}"})["id"] for n in range(1, 21)]
        athletes = create_athletes(api, rng, clubs, args.inscritos + 100, year)
        for number in range(args.anteriores):
            print("terminado", tournament(api, rng, f"Copa anterior {number + 1}", rng.sample(athletes, args.inscritos * 2 // 3), "finished", 1.0), flush=True)
        print("pesaje", tournament(api, rng, "Copa en pesaje", rng.sample(athletes, args.inscritos), "weigh_in", 0), flush=True)
        print("en curso", tournament(api, rng, "Copa en curso", rng.sample(athletes, args.inscritos), "in_progress", 0.5), flush=True)


if __name__ == "__main__":
    main()
