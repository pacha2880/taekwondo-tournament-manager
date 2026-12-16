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


def test_candidates_and_brackets_need_the_tournament_to_have_started(client, tournament):
    resp = client.get(f"/api/v1/tournaments/{tournament['id']}/exhibition-candidates")
    created = client.post(f"/api/v1/tournaments/{tournament['id']}/exhibition-brackets", json={"athlete_ids": [1, 2]})

    assert resp.status_code == 409
    assert created.status_code == 409


def test_brackets_are_created_between_champions_without_a_fight_and_listed_in_public(
    client, anon_client, scene, create_bracket, play_bracket, db_session
):
    tournament_id = scene["tournament_id"]
    candidates = _candidates(client, tournament_id)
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

    # Cuerpos inválidos, atletas que no son candidatos y un área de otro torneo («Exhibición en la cola», caso 3).
    for people, extra in [
        (("solo_a", "solo_a"), {}),
        (("solo_a",), {}),
        ((), {}),
        (("solo_a", "solo_b"), {"name": ""}),
        (("solo_a", "solo_b"), {"name": "x" * 61}),
    ]:
        assert create_bracket(*people, **extra).status_code == 422, (people, extra)
    not_candidates = client.post(
        f"/api/v1/tournaments/{tournament_id}/exhibition-brackets",
        json={"athlete_ids": [scene["solo_a"]["id"], scene["fighter_a"]["id"], scene["kid"]["id"], 99999]},
    )
    assert not_candidates.status_code == 422
    assert not_candidates.json()["detail"] == "No son campeones sin pelea de este torneo: Peleador A, Nino, 99999"
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()
    foreign_area = db_session.scalars(select(Area).where(Area.tournament_id == other["id"])).first()
    assert create_bracket("solo_a", "solo_b", area_id=foreign_area.id).status_code == 422
    assert client.get(f"/api/v1/tournaments/{tournament_id}/exhibition-brackets").json() == []

    first = create_bracket("solo_a", "solo_b", "solo_c")
    assert first.status_code == 201
    assert (first.json()["category_id"], first.json()["tournament_id"], first.json()["name"], first.json()["size"]) == (
        None,
        tournament_id,
        "Exhibición 1",
        4,
    )
    assert len(first.json()["matches"]) == 3
    second = create_bracket("solo_a", "solo_b").json()
    third = create_bracket("solo_a", "solo_c", name="Gran final").json()
    assert (second["name"], third["name"]) == ("Exhibición 2", "Gran final")

    # Un atleta puede estar en varias llaves y el candidato las cuenta.
    counts = {c["name"]: c["exhibition_brackets"] for c in _candidates(client, tournament_id)}
    assert counts == {"Solo A": 3, "Solo B": 2, "Solo C": 2, "Ultimo Habilitado": 0}

    listed = anon_client.get(f"/api/v1/tournaments/{tournament_id}/exhibition-brackets")
    one = anon_client.get(f"/api/v1/exhibition-brackets/{third['id']}")
    assert [b["id"] for b in listed.json()] == [first.json()["id"], second["id"], third["id"]]
    assert one.status_code == 200 and one.json() == third

    # Un campeón que peleó no es candidato.
    play_bracket(f"/api/v1/categories/{scene['fighter_a']['category_id']}/bracket")
    names = {c["name"] for c in _candidates(client, tournament_id)}
    assert not names & {"Peleador A", "Peleador B", "Nino", "Descalificado"}


def test_an_exhibition_match_is_played_and_a_bracket_is_deleted_only_without_rounds(
    client, anon_client, scene, create_bracket, score_rounds, db_session, monkeypatch
):
    bracket = create_bracket("solo_a", "solo_b").json()
    assert client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 204
    assert client.get(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 404
    bracket = create_bracket("solo_a", "solo_b").json()
    assert bracket["name"] == "Exhibición 1"
    [match] = bracket["matches"]

    assert client.get(f"/api/v1/matches/{match['id']}").json()["status"] == "pending"
    [_, _, third] = score_rounds(client, match["id"], (10, 0), (0, 10), (10, 0))
    assert third.status_code == 201
    played = client.get(f"/api/v1/matches/{match['id']}").json()
    assert played["status"] == "finished"
    assert played["athlete_red_name"] in {"Solo A", "Solo B"}
    assert played["winner_name"] == played["athlete_red_name"]
    assert len(played["round_scores"]) == 3

    with_rounds = client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}")
    assert with_rounds.status_code == 409
    assert with_rounds.json()["detail"] == "La llave ya tiene rounds cargados: no se puede borrar"

    # Una llave de categoría no es de exhibición.
    category_bracket = client.get(f"/api/v1/categories/{scene['fighter_a']['category_id']}/bracket").json()
    assert anon_client.get(f"/api/v1/exhibition-brackets/{category_bracket['id']}").status_code == 404
    assert client.delete(f"/api/v1/exhibition-brackets/{category_bracket['id']}").status_code == 404
    assert anon_client.get("/api/v1/exhibition-brackets/99999").status_code == 404
    assert category_bracket["name"] is None
    assert category_bracket["tournament_id"] == scene["tournament_id"]

    # La carrera de dos DELETE a la vez: la llave desaparece entre leerla y obtener el bloqueo del torneo.
    from app.api import exhibition
    from app.models import Bracket

    raced = create_bracket("solo_a", "solo_c").json()
    real_lock = exhibition.lock_tournament_or_404

    def lock_after_the_other_request_deleted_it(db, tournament_id):
        tournament = real_lock(db, tournament_id)
        db_session.delete(db_session.get(Bracket, raced["id"]))
        db_session.commit()
        return tournament

    monkeypatch.setattr(exhibition, "lock_tournament_or_404", lock_after_the_other_request_deleted_it)

    resp = client.delete(f"/api/v1/exhibition-brackets/{raced['id']}")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Llave de exhibición no encontrada"


def test_finish_waits_for_the_exhibition_brackets_and_podiums_and_ranking_ignore_them(
    client, scene, create_bracket, play_bracket
):
    base = f"/api/v1/tournaments/{scene['tournament_id']}"
    play_bracket(f"/api/v1/categories/{scene['fighter_a']['category_id']}/bracket")
    before = (client.get(f"{base}/podiums").json(), client.get(f"{base}/ranking").json())
    bracket = create_bracket("solo_a", "solo_b", "solo_c", name="Gran final").json()

    blocked = client.post(f"{base}/finish")

    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Quedan combates por jugar en: Gran final"
    play_bracket(f"/api/v1/exhibition-brackets/{bracket['id']}")
    assert (client.get(f"{base}/podiums").json(), client.get(f"{base}/ranking").json()) == before
    assert client.post(f"{base}/finish").status_code == 200
    assert client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 409
    assert create_bracket("solo_a", "solo_c").status_code == 409
