"""Llaves de exhibición: entre campeones sin pelea, sin categoría, y sin efecto en podios ni ranking."""

import itertools

import pytest
from sqlalchemy import select

from app.models import Area, Registration, WeighInStatus

_ci = itertools.count(9000000)


@pytest.fixture()
def scene(client, club, tournament, find_category, db_session, set_tournament_status):
    """Torneo en curso. Campeones sin pelea: `solo_a`, `solo_b` y `solo_c` (únicos inscritos de su categoría) y
    `last_enabled` (los otros dos de su categoría, descalificados). Además: `fighter_a` y `fighter_b` (se pelean la
    final de su categoría), `disqualified` (único inscrito, descalificado) y `kid` (Festival)."""
    other_club = client.post("/api/v1/clubs", json={"name": "Dojang Norte"}).json()
    tournament_id = tournament["id"]
    registrations = {}

    def enroll(name, club_id, weight, birth_date="2012-01-01"):
        ci = next(_ci)
        athlete = client.post(
            "/api/v1/athletes",
            json={
                "name": name,
                "ci": str(ci),
                "birth_date": birth_date,
                "gender": "male",
                "grade": "kup_6",
                "weight_kg": weight,
                "club_id": club_id,
            },
        ).json()
        if birth_date == "2012-01-01":
            weight_label = {35: "33.1–37 kg", 40.5: "37.1–41 kg", 43: "41.1–45 kg", 47: "45.1–49 kg", 55: "53.1–57 kg", 59: "57.1–61 kg"}
            category = find_category(tournament_id, "male", "Cadete", weight_label[weight])
        else:
            categories = client.get("/api/v1/categories", params={"tournament_id": tournament_id}).json()
            category = next(c for c in categories if c["is_festival"] and c["gender"] == "male")
        resp = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
        assert resp.status_code == 201, resp.json()
        registrations[name] = resp.json()["id"]
        return {"id": athlete["id"], "name": name, "category_id": category["id"]}

    people = {
        "solo_a": enroll("Solo A", club["id"], 35),
        "solo_b": enroll("Solo B", other_club["id"], 40.5),
        "solo_c": enroll("Solo C", club["id"], 43),
        "last_enabled": enroll("Ultimo Habilitado", club["id"], 47),
        "fighter_a": enroll("Peleador A", club["id"], 55),
        "fighter_b": enroll("Peleador B", other_club["id"], 55),
        "disqualified": enroll("Descalificado", club["id"], 59),
        "kid": enroll("Nino", club["id"], 20, birth_date="2018-01-01"),
    }
    # Los dos que se enfrentan al último habilitado de su llave, en la misma categoría que él.
    for name in ("Descalificado 1", "Descalificado 2"):
        enroll(name, other_club["id"], 47)
    set_tournament_status(client, tournament_id, "weigh_in")
    for name in ("Descalificado", "Descalificado 1", "Descalificado 2"):
        db_session.get(Registration, registrations[name]).weigh_in_status = WeighInStatus.DISQUALIFIED
    db_session.commit()
    set_tournament_status(client, tournament_id, "in_progress")
    return {"tournament_id": tournament_id, **people}


@pytest.fixture()
def create_bracket(client, scene):
    def _create(*people, **extra):
        return client.post(
            f"/api/v1/tournaments/{scene['tournament_id']}/exhibition-brackets",
            json={"athlete_ids": [scene[p]["id"] for p in people], **extra},
        )

    return _create


@pytest.fixture()
def play_bracket(client, score_rounds):
    """Juega todos los combates de la llave (gana el lado rojo), ronda por ronda."""

    def _play(bracket_url):
        matches = client.get(bracket_url).json()["matches"]
        for round_number in range(1, max(m["round_number"] for m in matches) + 1):
            for match in client.get(bracket_url).json()["matches"]:
                ready = match["athlete_red_id"] and match["athlete_blue_id"] and match["status"] == "pending"
                if match["round_number"] == round_number and ready:
                    score_rounds(client, match["id"], (10, 0), (10, 0))
        return client.get(bracket_url).json()

    return _play


def _candidates(client, tournament_id):
    resp = client.get(f"/api/v1/tournaments/{tournament_id}/exhibition-candidates")
    assert resp.status_code == 200
    return resp.json()


def test_candidates_are_the_champions_without_a_fight(client, scene):
    candidates = _candidates(client, scene["tournament_id"])

    assert {c["name"] for c in candidates} == {"Solo A", "Solo B", "Solo C", "Ultimo Habilitado"}
    solo_a = next(c for c in candidates if c["name"] == "Solo A")
    assert solo_a == {
        "id": scene["solo_a"]["id"],
        "name": "Solo A",
        "club_id": solo_a["club_id"],
        "club_name": "Dojang Central",
        "category_id": scene["solo_a"]["category_id"],
        "category_name": client.get(f"/api/v1/categories/{scene['solo_a']['category_id']}").json()["name"],
        "exhibition_brackets": 0,
    }


def test_a_champion_with_a_fight_is_not_a_candidate(client, scene, play_bracket):
    play_bracket(f"/api/v1/categories/{scene['fighter_a']['category_id']}/bracket")

    names = {c["name"] for c in _candidates(client, scene["tournament_id"])}

    assert not names & {"Peleador A", "Peleador B", "Nino", "Descalificado"}


def test_candidates_need_the_tournament_to_have_started(client, tournament):
    resp = client.get(f"/api/v1/tournaments/{tournament['id']}/exhibition-candidates")

    assert resp.status_code == 409


def test_create_a_bracket_with_the_default_name(client, scene, create_bracket):
    resp = create_bracket("solo_a", "solo_b", "solo_c")

    assert resp.status_code == 201
    bracket = resp.json()
    assert (bracket["category_id"], bracket["tournament_id"], bracket["name"], bracket["size"]) == (
        None,
        scene["tournament_id"],
        "Exhibición 1",
        4,
    )
    assert len(bracket["matches"]) == 3
    assert create_bracket("solo_a", "solo_b").json()["name"] == "Exhibición 2"


def test_create_a_bracket_with_its_own_name(create_bracket):
    resp = create_bracket("solo_a", "solo_b", name="Gran final")

    assert resp.json()["name"] == "Gran final"


def test_an_athlete_can_be_in_several_brackets_and_the_candidate_counts_them(client, scene, create_bracket):
    create_bracket("solo_a", "solo_b")
    create_bracket("solo_a", "solo_c")

    counts = {c["name"]: c["exhibition_brackets"] for c in _candidates(client, scene["tournament_id"])}

    assert counts == {"Solo A": 2, "Solo B": 1, "Solo C": 1, "Ultimo Habilitado": 0}


@pytest.mark.parametrize(
    "people,extra",
    [
        (("solo_a", "solo_a"), {}),
        (("solo_a",), {}),
        ((), {}),
        (("solo_a", "solo_b"), {"name": ""}),
        (("solo_a", "solo_b"), {"name": "x" * 61}),
    ],
)
def test_invalid_bodies_are_422(create_bracket, people, extra):
    assert create_bracket(*people, **extra).status_code == 422


def test_an_athlete_who_is_not_a_candidate_is_422_with_the_names(client, scene, create_bracket):
    resp = client.post(
        f"/api/v1/tournaments/{scene['tournament_id']}/exhibition-brackets",
        json={"athlete_ids": [scene["solo_a"]["id"], scene["fighter_a"]["id"], scene["kid"]["id"], 99999]},
    )

    assert resp.status_code == 422
    assert resp.json()["detail"] == "No son campeones sin pelea de este torneo: Peleador A, Nino, 99999"
    assert client.get(f"/api/v1/tournaments/{scene['tournament_id']}/exhibition-brackets").json() == []


def test_a_bracket_cannot_be_created_before_the_tournament_is_in_progress(client, tournament):
    resp = client.post(f"/api/v1/tournaments/{tournament['id']}/exhibition-brackets", json={"athlete_ids": [1, 2]})

    assert resp.status_code == 409


def test_an_exhibition_match_is_played_with_two_rounds(client, scene, create_bracket, score_rounds):
    bracket = create_bracket("solo_a", "solo_b").json()
    [match] = bracket["matches"]

    assert client.get(f"/api/v1/matches/{match['id']}").json()["status"] == "pending"
    [_, _, third] = score_rounds(client, match["id"], (10, 0), (0, 10), (10, 0))
    assert third.status_code == 201
    played = client.get(f"/api/v1/matches/{match['id']}").json()
    assert played["status"] == "finished"
    assert played["athlete_red_name"] in {"Solo A", "Solo B"}
    assert played["winner_name"] == played["athlete_red_name"]
    assert len(played["round_scores"]) == 3


def test_exhibition_brackets_are_public_and_listed_in_order(client, anon_client, scene, create_bracket):
    first = create_bracket("solo_a", "solo_b").json()
    second = create_bracket("solo_a", "solo_c").json()

    listed = anon_client.get(f"/api/v1/tournaments/{scene['tournament_id']}/exhibition-brackets")
    one = anon_client.get(f"/api/v1/exhibition-brackets/{second['id']}")

    assert [b["id"] for b in listed.json()] == [first["id"], second["id"]]
    assert one.status_code == 200 and one.json() == second


def test_a_category_bracket_is_not_an_exhibition_bracket(client, scene, anon_client):
    category_bracket = client.get(f"/api/v1/categories/{scene['fighter_a']['category_id']}/bracket").json()

    assert anon_client.get(f"/api/v1/exhibition-brackets/{category_bracket['id']}").status_code == 404
    assert client.delete(f"/api/v1/exhibition-brackets/{category_bracket['id']}").status_code == 404
    assert anon_client.get("/api/v1/exhibition-brackets/99999").status_code == 404
    assert category_bracket["name"] is None
    assert category_bracket["tournament_id"] == scene["tournament_id"]


def test_a_bracket_without_rounds_is_deleted(client, scene, create_bracket):
    bracket = create_bracket("solo_a", "solo_b").json()

    resp = client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}")

    assert resp.status_code == 204
    assert client.get(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 404
    assert create_bracket("solo_a", "solo_b").json()["name"] == "Exhibición 1"


def test_a_bracket_with_rounds_is_not_deleted(client, create_bracket, score_rounds):
    bracket = create_bracket("solo_a", "solo_b").json()
    score_rounds(client, bracket["matches"][0]["id"], (10, 0))

    resp = client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}")

    assert resp.status_code == 409
    assert resp.json()["detail"] == "La llave ya tiene rounds cargados: no se puede borrar"


def test_finish_waits_for_the_exhibition_brackets(client, scene, create_bracket, play_bracket):
    play_bracket(f"/api/v1/categories/{scene['fighter_a']['category_id']}/bracket")
    bracket = create_bracket("solo_a", "solo_b", name="Gran final").json()
    finish_url = f"/api/v1/tournaments/{scene['tournament_id']}/finish"

    blocked = client.post(finish_url)

    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Quedan combates por jugar en: Gran final"
    play_bracket(f"/api/v1/exhibition-brackets/{bracket['id']}")
    assert client.post(finish_url).status_code == 200
    assert client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 409
    assert create_bracket("solo_a", "solo_c").status_code == 409


def test_podiums_and_ranking_ignore_the_exhibition_brackets(client, scene, create_bracket, play_bracket):
    base = f"/api/v1/tournaments/{scene['tournament_id']}"
    before = (client.get(f"{base}/podiums").json(), client.get(f"{base}/ranking").json())

    bracket = create_bracket("solo_a", "solo_b", "solo_c").json()
    play_bracket(f"/api/v1/exhibition-brackets/{bracket['id']}")

    assert (client.get(f"{base}/podiums").json(), client.get(f"{base}/ranking").json()) == before


def test_deleting_a_bracket_that_another_request_deleted_while_waiting_for_the_lock_is_404(
    client, scene, create_bracket, db_session, monkeypatch
):
    # La carrera de dos DELETE a la vez: la llave desaparece entre leerla y obtener el bloqueo del torneo.
    from app.api import exhibition
    from app.models import Bracket

    bracket = create_bracket("solo_a", "solo_b").json()
    real_lock = exhibition.lock_tournament_or_404

    def lock_after_the_other_request_deleted_it(db, tournament_id):
        tournament = real_lock(db, tournament_id)
        db_session.delete(db_session.get(Bracket, bracket["id"]))
        db_session.commit()
        return tournament

    monkeypatch.setattr(exhibition, "lock_tournament_or_404", lock_after_the_other_request_deleted_it)

    resp = client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Llave de exhibición no encontrada"


def test_caso_3_de_la_cola_un_area_de_otro_torneo_es_422_y_no_se_crea_la_llave(client, scene, create_bracket, db_session):
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()
    foreign_area = db_session.scalars(select(Area).where(Area.tournament_id == other["id"])).first()

    resp = create_bracket("solo_a", "solo_b", area_id=foreign_area.id)

    assert resp.status_code == 422
    assert client.get(f"/api/v1/tournaments/{scene['tournament_id']}/exhibition-brackets").json() == []
