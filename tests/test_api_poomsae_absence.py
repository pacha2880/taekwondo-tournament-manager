import pytest

from app.models import Category, Tournament, TournamentStatus
from tests.test_api_poomsae_scores import enroll, put, ranking, scene, team_headers  # noqa: F401 (fixture)


def mark(client, registration_id, reason="no_show", **kwargs):
    return client.put(f"/api/v1/registrations/{registration_id}/poomsae-absence", json={"reason": reason}, **kwargs)


def unmark(client, registration_id, **kwargs):
    return client.delete(f"/api/v1/registrations/{registration_id}/poomsae-absence", **kwargs)


def registration_absence(client, registration_id):
    rows = client.get("/api/v1/registrations").json()
    return next(r for r in rows if r["id"] == registration_id)["poomsae_absence"]


def test_caso_1_marca_ausente_y_la_inscripcion_y_la_clasificacion_lo_muestran(client, scene):
    assert registration_absence(client, scene["a"]) is None

    resp = mark(client, scene["a"])

    assert resp.status_code == 200 and resp.json() == {"registration_id": scene["a"], "reason": "no_show"}
    assert registration_absence(client, scene["a"]) == "no_show"
    assert mark(client, scene["a"], "withdrawn").json()["reason"] == "withdrawn"
    rows = {r["name"]: r for r in ranking(client, scene["category"]).json()}
    assert rows["Ana"]["absence"] == "withdrawn" and rows["Beto"]["absence"] is None


def test_caso_2_con_puntaje_cargado_da_409(client, scene):
    put(client, scene["a"], 7)

    resp = mark(client, scene["a"])

    assert resp.status_code == 409 and resp.json()["detail"] == "El competidor ya tiene puntaje: el admin lo corrige a nulo primero"
    assert registration_absence(client, scene["a"]) is None
    client.post(f"/api/v1/registrations/{scene['a']}/poomsae-score/corrections", json={"score": None})
    assert mark(client, scene["a"]).status_code == 200


def test_caso_3_cargar_puntaje_a_un_ausente_da_409(client, scene):
    mark(client, scene["a"])

    resp = put(client, scene["a"], 7)

    assert resp.status_code == 409 and resp.json()["detail"] == "El competidor está marcado ausente: quitá la marca para cargarle puntaje"
    assert ranking(client, scene["category"]).json()[-1]["score"] is None


def test_caso_4_quitar_la_marca_lo_devuelve_a_competir(client, scene):
    mark(client, scene["a"])

    assert unmark(client, scene["a"]).status_code == 204
    assert registration_absence(client, scene["a"]) is None
    assert put(client, scene["a"], 7).status_code == 200


def test_caso_4_quitar_sin_marca_es_un_204_para_que_el_reintento_no_falle(client, scene):
    mark(client, scene["a"])
    assert unmark(client, scene["a"]).status_code == 204

    assert unmark(client, scene["a"]).status_code == 204
    assert registration_absence(client, scene["a"]) is None
    assert put(client, scene["a"], 7).status_code == 200


def test_caso_4_quitar_sin_marca_no_toca_el_puntaje_cargado(client, scene):
    assert put(client, scene["a"], 7).status_code == 200

    assert unmark(client, scene["a"]).status_code == 204
    assert registration_absence(client, scene["a"]) is None
    ranking = client.get(f"/api/v1/categories/{scene['category']}/poomsae-ranking").json()
    assert next(r["score"] for r in ranking if r["registration_id"] == scene["a"]) == 7


@pytest.mark.parametrize("status", [TournamentStatus.WEIGH_IN, TournamentStatus.FINISHED])
def test_caso_5_solo_con_el_torneo_en_curso(client, scene, db_session, status):
    mark(client, scene["a"])
    db_session.get(Tournament, scene["tournament"]).stored_status = status
    db_session.commit()

    assert mark(client, scene["b"]).status_code == 409
    assert unmark(client, scene["a"]).status_code == 409


def test_caso_5_combate_inexistente_y_motivo_invalido(client, scene, club, db_session):
    [combat] = enroll(db_session, club, db_session.get(Category, scene["combat"]["id"]), ["Zoe"])

    resp = mark(client, combat)

    assert resp.status_code == 422 and resp.json()["detail"] == "La inscripción no es de poomsae"
    assert unmark(client, combat).status_code == 422
    assert mark(client, 999999).status_code == 404 and unmark(client, 999999).status_code == 404
    assert mark(client, scene["a"], "otro").status_code == 422
    assert client.put(f"/api/v1/registrations/{scene['a']}/poomsae-absence", json={}).status_code == 422


def test_caso_6_finish_acepta_puntaje_o_ausente_y_nombra_solo_lo_que_falta(client, scene, db_session):
    url = f"/api/v1/tournaments/{scene['tournament']}/finish"
    put(client, scene["a"], 7)
    mark(client, scene["b"])

    resp = client.post(url)

    name = db_session.get(Category, scene["category"]).name
    assert resp.status_code == 409 and resp.json()["detail"] == f"Faltan puntajes de poomsae en: {name}"
    mark(client, scene["c"], "withdrawn")
    assert client.post(url).status_code == 200


def test_caso_6_si_todos_estan_ausentes_finish_pasa(client, scene):
    for who in ("a", "b", "c"):
        mark(client, scene[who])

    assert client.post(f"/api/v1/tournaments/{scene['tournament']}/finish").status_code == 200


def test_caso_7_los_ausentes_van_al_final_sin_lugar_ni_medalla_ni_entrega(client, scene):
    put(client, scene["b"], 8)
    mark(client, scene["a"])

    rows = ranking(client, scene["category"]).json()

    assert [(r["name"], r["place"], r["absence"]) for r in rows] == [("Beto", 1, None), ("Carla", None, None), ("Ana", None, "no_show")]
    tournament = scene["tournament"]
    podium = next(p for p in client.get(f"/api/v1/tournaments/{tournament}/podiums").json() if p["category_id"] == scene["category"])
    assert podium["gold"]["name"] == "Beto" and podium["silver"] is None and podium["bronze"] is None
    awards = {a["registration_id"]: a for a in client.get(f"/api/v1/tournaments/{tournament}/awards").json()}
    assert awards[scene["a"]]["place_min"] is None
    assert client.put(f"/api/v1/registrations/{scene['a']}/award").status_code == 409


def test_caso_7_el_unico_inscrito_sigue_contando_a_los_ausentes(client, scene, db_session):
    group = db_session.get(Category, scene["category"]).grade_group
    group.poomsae_min_gold = 9
    db_session.commit()
    put(client, scene["a"], 5)
    mark(client, scene["b"])
    mark(client, scene["c"])

    podium = next(p for p in client.get(f"/api/v1/tournaments/{scene['tournament']}/podiums").json() if p["category_id"] == scene["category"])

    assert podium["gold"]["name"] == "Ana"


def test_caso_8_permisos(client, anon_client, scene):
    url = f"/api/v1/registrations/{scene['a']}/poomsae-absence"
    assert anon_client.put(url, json={"reason": "no_show"}).status_code == 401
    assert anon_client.delete(url).status_code == 401
    for role in ("inspector", "weigh_in", "awards"):
        headers = team_headers(client, role)
        assert anon_client.put(url, json={"reason": "no_show"}, headers=headers).status_code == 403
        assert anon_client.delete(url, headers=headers).status_code == 403
    headers = team_headers(client, "control_table")
    assert anon_client.put(url, json={"reason": "no_show"}, headers=headers).status_code == 200
    assert anon_client.delete(url, headers=headers).status_code == 204
