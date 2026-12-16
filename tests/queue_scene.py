import itertools

WEIGHTS = {
    "A": (35, "33.1–37 kg"),
    "B": (40.5, "37.1–41 kg"),
    "C": (43, "41.1–45 kg"),
    "D": (47, "45.1–49 kg"),
    "E": (55, "53.1–57 kg"),
    "F": (59, "57.1–61 kg"),
}
_ci = itertools.count(8000000)


def _clubs(client):
    clubs = client.get("/api/v1/clubs").json()
    wanted = ["Club Norte", "Club Sur"]
    by_name = {club["name"]: club for club in clubs}
    return [by_name.get(name) or client.post("/api/v1/clubs", json={"name": name}).json() for name in wanted]


def enroll_field(client, find_category, tournament_id, athletes_per_category_letter):
    clubs = _clubs(client)
    categories = {}
    for letter, count in athletes_per_category_letter.items():
        weight_that_fits, weight_label = WEIGHTS[letter]
        category = find_category(tournament_id, "male", "Cadete", weight_label)
        categories[letter] = category
        for i in range(count):
            athlete = client.post(
                "/api/v1/athletes",
                json={
                    "name": f"Atleta {letter}{i}",
                    "ci": str(next(_ci)),
                    "birth_date": "2012-01-01",
                    "gender": "male",
                    "grade": "kup_6",
                    "weight_kg": weight_that_fits,
                    "club_id": clubs[i % len(clubs)]["id"],
                },
            ).json()
            resp = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
            assert resp.status_code == 201, resp.json()
    return categories


def areas_of(client, tournament_id):
    return client.get(f"/api/v1/tournaments/{tournament_id}/areas").json()


def queue_of(client, area_id):
    resp = client.get(f"/api/v1/areas/{area_id}/queue")
    assert resp.status_code == 200, resp.json()
    return resp.json()


def keys(queue):
    return [(m["category_id"], m["round_number"], m["slot"]) for m in queue]


def assert_contiguous(queue):
    assert [m["queue_position"] for m in queue] == list(range(1, len(queue) + 1))


def category_areas(client, tournament_id):
    return {c["id"]: c["area_id"] for c in client.get("/api/v1/categories", params={"tournament_id": tournament_id}).json()}


def find_match(queue, category, round_number, slot=None):
    found = [m for m in queue if m["category_id"] == category["id"] and m["round_number"] == round_number]
    return next(m for m in found if slot is None or m["slot"] == slot)


def champion_ids(client, tournament_id):
    return [c["id"] for c in client.get(f"/api/v1/tournaments/{tournament_id}/exhibition-candidates").json()]


def create_exhibition(client, tournament_id, athlete_ids, **extra):
    resp = client.post(
        f"/api/v1/tournaments/{tournament_id}/exhibition-brackets", json={"athlete_ids": athlete_ids, **extra}
    )
    assert resp.status_code == 201, resp.json()
    return resp.json()
