import itertools
from datetime import date

import pytest
from sqlalchemy import select

from app.auth import create_access_token
from app.models import Athlete, Category, Discipline, Registration, Tournament, TournamentStatus, WeighInStatus


_ci_numbers = itertools.count()


def make_poomsae_category(db, like: Category) -> Category:
    poomsae = Category(
        tournament_id=like.tournament_id,
        discipline=Discipline.POOMSAE,
        gender=like.gender,
        age_label=like.age_label,
        min_age=like.min_age,
        max_age=like.max_age,
        weight_label="Todos los pesos",
        grade_group_id=like.grade_group_id,
        age_division_id=like.age_division_id,
    )
    db.add(poomsae)
    db.flush()
    return poomsae


def enroll(db, club, category: Category, names: list[str]) -> list[int]:
    ids = []
    for name in names:
        athlete = Athlete(
            name=name, ci=str(5_000_000 + next(_ci_numbers)), birth_date=date(2012, 1, 1),
            gender=category.gender, grade="kup_6", weight_kg=40, club_id=club["id"],
        )
        db.add(athlete)
        db.flush()
        registration = Registration(athlete_id=athlete.id, category_id=category.id, weigh_in_status=WeighInStatus.NOT_REQUIRED)
        db.add(registration)
        db.flush()
        ids.append(registration.id)
    db.commit()
    return ids


@pytest.fixture()
def scene(client, club, category, db_session, set_tournament_status):
    set_tournament_status(client, category["tournament_id"], "in_progress")
    poomsae = make_poomsae_category(db_session, db_session.get(Category, category["id"]))
    a, b, c = enroll(db_session, club, poomsae, ["Ana", "Beto", "Carla"])
    return {"category": poomsae.id, "tournament": category["tournament_id"], "a": a, "b": b, "c": c, "combat": category}


def put(client, registration_id, score, **kwargs):
    return client.put(f"/api/v1/registrations/{registration_id}/poomsae-score", json={"score": score}, **kwargs)


def correct(client, registration_id, score, **kwargs):
    return client.post(f"/api/v1/registrations/{registration_id}/poomsae-score/corrections", json={"score": score}, **kwargs)


def log(client, registration_id):
    return client.get(f"/api/v1/registrations/{registration_id}/poomsae-score/corrections")


def ranking(client, category_id, **kwargs):
    return client.get(f"/api/v1/categories/{category_id}/poomsae-ranking", **kwargs)


def team_headers(client, role):
    resp = client.post("/api/v1/team-users", json={"username": f"u_{role}", "password": "clave-de-prueba", "roles": [role]})
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {create_access_token(f'u_{role}', team=True)}"}


def test_caso_1_carga_el_puntaje(client, scene):
    resp = put(client, scene["a"], 7.835)

    assert resp.status_code == 200
    body = resp.json()
    assert body["registration_id"] == scene["a"] and body["score"] == 7.835
    assert body["recorded_by"] == "admin" and body["recorded_at"].endswith(("Z", "+00:00")) and body["corrections"] == []


@pytest.mark.parametrize("score,status", [(7.8350, 200), (8, 200), (0.0001, 200), (0, 200), (10, 200), (7.83501, 422)])
def test_caso_2_hasta_cuatro_decimales(client, scene, score, status):
    assert put(client, scene["a"], score).status_code == status


@pytest.mark.parametrize("raw", ["NaN", "Infinity"])
def test_caso_2_nan_e_infinito_dan_422(client, scene, raw):
    resp = client.put(f"/api/v1/registrations/{scene['a']}/poomsae-score", content=f'{{"score": {raw}}}', headers={"Content-Type": "application/json"})
    assert resp.status_code == 422


@pytest.mark.parametrize("score", [-0.1, 10.0001, 11])
def test_caso_3_fuera_de_rango(client, scene, score):
    assert put(client, scene["a"], score).status_code == 422


@pytest.mark.parametrize("status", [TournamentStatus.WEIGH_IN, TournamentStatus.FINISHED])
def test_caso_4_solo_con_el_torneo_en_curso(client, scene, db_session, status):
    db_session.get(Tournament, scene["tournament"]).stored_status = status
    db_session.commit()

    assert put(client, scene["a"], 7).status_code == 409


def test_caso_5_inscripcion_de_combate_o_inexistente(client, scene, club, db_session):
    [combat] = enroll(db_session, club, db_session.get(Category, scene["combat"]["id"]), ["Zoe"])

    resp = put(client, combat, 7)

    assert resp.status_code == 422 and resp.json()["detail"] == "La inscripción no es de poomsae"
    assert put(client, 999999, 7).status_code == 404


def test_caso_6_no_puede_igualar_el_puntaje_de_otro_de_la_categoria(client, scene, db_session, club):
    assert put(client, scene["a"], 7.835).status_code == 200

    resp = put(client, scene["b"], 7.8350)

    assert resp.status_code == 422
    assert resp.json()["detail"] == "Otro competidor de la categoría ya tiene ese puntaje: cargá el del desempate"
    assert ranking(client, scene["category"]).json()[0]["score"] == 7.835
    other = make_poomsae_category(db_session, db_session.get(Category, scene["category"]))
    other.age_label = "Otra"
    [other_registration] = enroll(db_session, club, other, ["Dani"])
    assert put(client, other_registration, 7.835).status_code == 200


def test_caso_7_una_sola_carga(client, scene):
    put(client, scene["a"], 7)

    resp = put(client, scene["a"], 8)

    assert resp.status_code == 409 and resp.json()["detail"] == "El competidor ya tiene puntaje: lo corrige el admin"


def test_caso_7_reenviar_el_mismo_puntaje_responde_200_sin_cambiar_nada(client, anon_client, scene, clock):
    first = put(client, scene["a"], 7.835).json()
    clock.advance(minutes=5)

    resp = put(anon_client, scene["a"], 7.8350, headers=team_headers(client, "control_table"))

    assert resp.status_code == 200 and resp.json() == first
    assert log(client, scene["a"]).json() == []


def test_caso_7_reenviar_el_mismo_puntaje_con_el_torneo_terminado_sigue_siendo_409(client, scene, db_session):
    put(client, scene["a"], 7)
    db_session.get(Tournament, scene["tournament"]).stored_status = TournamentStatus.FINISHED
    db_session.commit()

    assert put(client, scene["a"], 7).status_code == 409


def test_caso_8_permisos(client, anon_client, scene, account_headers):
    assert anon_client.put(f"/api/v1/registrations/{scene['a']}/poomsae-score", json={"score": 7}).status_code == 401
    for role in ("inspector", "weigh_in", "awards"):
        assert put(anon_client, scene["a"], 7, headers=team_headers(client, role)).status_code == 403
    assert put(anon_client, scene["a"], 7, headers=account_headers()).status_code == 403
    resp = put(anon_client, scene["b"], 7, headers=team_headers(client, "control_table"))
    assert resp.status_code == 200 and resp.json()["recorded_by"] == "u_control_table"


def test_caso_corregir_1_reemplaza_y_anota_la_bitacora(client, clock, scene):
    first = put(client, scene["a"], 7.835).json()
    clock.advance(minutes=10)

    resp = correct(client, scene["a"], 7.9)

    assert resp.status_code == 200 and resp.json()["score"] == 7.9
    assert resp.json()["recorded_by"] == first["recorded_by"] and resp.json()["recorded_at"] == first["recorded_at"]
    [entry] = log(client, scene["a"]).json()
    assert entry["corrected_by"] == "admin" and entry["previous_score"] == 7.835 and entry["corrected_at"]


def test_caso_corregir_2_pasado_el_plazo_409_y_corre_desde_la_carga_original(client, clock, scene):
    put(client, scene["a"], 7)
    clock.advance(minutes=20)
    assert correct(client, scene["a"], 7.1).status_code == 200
    clock.advance(minutes=11)

    resp = correct(client, scene["a"], 7.2)

    assert resp.status_code == 409 and resp.json()["detail"] == "Pasó el plazo para corregir este puntaje"


def test_caso_corregir_3_null_borra_y_se_puede_volver_a_cargar(client, clock, scene):
    put(client, scene["a"], 7.5)
    clock.advance(minutes=29)

    nulled = correct(client, scene["a"], None)
    assert nulled.status_code == 204 and nulled.content == b""
    assert ranking(client, scene["category"]).json()[-1]["score"] is None
    assert [e["previous_score"] for e in log(client, scene["a"]).json()] == [7.5]
    clock.advance(minutes=29)
    assert put(client, scene["a"], 7.6).status_code == 200
    assert correct(client, scene["a"], 7.7).status_code == 200


def test_caso_corregir_4_sin_puntaje_inexistente_y_de_combate(client, scene, club, db_session):
    assert correct(client, scene["a"], 7).status_code == 409
    assert correct(client, 999999, 7).status_code == 404
    [combat] = enroll(db_session, club, db_session.get(Category, scene["combat"]["id"]), ["Zoe"])
    assert correct(client, combat, 7).status_code == 422


def test_caso_corregir_5_empate_con_otro_422_pero_con_el_propio_200(client, scene):
    put(client, scene["a"], 7)
    put(client, scene["b"], 8)

    assert correct(client, scene["a"], 8).status_code == 422
    assert correct(client, scene["a"], 7).status_code == 200
    assert len(log(client, scene["a"]).json()) == 1


def test_caso_corregir_6_sin_score_422(client, scene):
    put(client, scene["a"], 7)

    resp = client.post(f"/api/v1/registrations/{scene['a']}/poomsae-score/corrections", json={})

    assert resp.status_code == 422


@pytest.mark.parametrize("score", [7.12345, -1, 10.5])
def test_caso_corregir_6_formato_y_rango(client, scene, score):
    put(client, scene["a"], 7)

    assert correct(client, scene["a"], score).status_code == 422


def test_caso_corregir_7_torneo_finished(client, scene, db_session):
    put(client, scene["a"], 7)
    db_session.get(Tournament, scene["tournament"]).stored_status = TournamentStatus.FINISHED
    db_session.commit()

    assert correct(client, scene["a"], 8).status_code == 409


def test_caso_corregir_8_solo_admin(client, anon_client, scene):
    put(client, scene["a"], 7)
    url = f"/api/v1/registrations/{scene['a']}/poomsae-score/corrections"

    assert anon_client.post(url, json={"score": 8}).status_code == 401
    assert anon_client.get(url).status_code == 401
    for role in ("control_table", "inspector"):
        headers = team_headers(client, role)
        assert anon_client.post(url, json={"score": 8}, headers=headers).status_code == 403
        assert anon_client.get(url, headers=headers).status_code == 403


def test_caso_corregir_9_dos_correcciones_dos_filas(client, scene):
    put(client, scene["a"], 7)
    correct(client, scene["a"], 7.5)
    correct(client, scene["a"], 8)

    assert [e["previous_score"] for e in log(client, scene["a"]).json()] == [7, 7.5]


def test_caso_corregir_10_la_bitacora_viene_ordenada_y_vacia_sin_correcciones(client, scene):
    put(client, scene["a"], 7)
    assert log(client, scene["a"]).json() == []
    correct(client, scene["a"], None)

    assert [e["previous_score"] for e in log(client, scene["a"]).json()] == [7]


def test_caso_corregir_11_la_clasificacion_se_recalcula_al_leer(client, scene):
    put(client, scene["a"], 7)
    put(client, scene["b"], 8)
    assert [r["place"] for r in ranking(client, scene["category"]).json()[:2]] == [1, 2]

    correct(client, scene["a"], 9)

    assert [r["registration_id"] for r in ranking(client, scene["category"]).json()[:2]] == [scene["a"], scene["b"]]


def test_caso_clasificacion_1_ordena_por_puntaje_y_los_sin_puntaje_al_final(client, scene):
    put(client, scene["a"], 7.9)
    put(client, scene["b"], 8.1)

    rows = ranking(client, scene["category"]).json()

    assert [(r["name"], r["score"], r["place"]) for r in rows] == [("Beto", 8.1, 1), ("Ana", 7.9, 2), ("Carla", None, None)]


def test_caso_clasificacion_2_campos_publicos(client, scene):
    [row] = ranking(client, scene["category"]).json()[:1]

    assert set(row) == {"registration_id", "athlete_id", "name", "club_name", "score", "place", "absence"}


def test_caso_clasificacion_3_visibilidad_sin_token(client, anon_client, scene, db_session):
    tournament = db_session.get(Tournament, scene["tournament"])
    tournament.registration_deadline = None
    url = f"/api/v1/categories/{scene['category']}/poomsae-ranking"
    for status, expected in [(TournamentStatus.DRAFT, 404), (TournamentStatus.REGISTRATION_OPEN, 403), (TournamentStatus.WEIGH_IN, 200)]:
        tournament.stored_status = status
        db_session.commit()
        resp = anon_client.get(url)
        assert resp.status_code == expected
        if expected == 200:
            assert [(r["name"], r["score"], r["place"]) for r in resp.json()] == [("Ana", None, None), ("Beto", None, None), ("Carla", None, None)]
        assert ranking(client, scene["category"]).status_code == 200


def test_caso_clasificacion_4_categoria_de_combate_o_inexistente(client, scene):
    resp = ranking(client, scene["combat"]["id"])

    assert resp.status_code == 422 and resp.json()["detail"] == "La categoría no es de poomsae"
    assert ranking(client, 999999).status_code == 404


def test_caso_clasificacion_5_se_reordena_al_leer(client, scene):
    put(client, scene["a"], 7)
    put(client, scene["b"], 8)
    put(client, scene["c"], 9)

    assert [r["name"] for r in ranking(client, scene["category"]).json()] == ["Carla", "Beto", "Ana"]


def test_caso_finish_exige_todos_los_puntajes(client, scene, db_session):
    url = f"/api/v1/tournaments/{scene['tournament']}/finish"
    put(client, scene["a"], 7)
    put(client, scene["b"], 8)

    resp = client.post(url)

    name = db_session.get(Category, scene["category"]).name
    assert resp.status_code == 409 and resp.json()["detail"] == f"Faltan puntajes de poomsae en: {name}"
    put(client, scene["c"], 9)
    assert client.post(url).status_code == 200


def test_caso_finish_una_categoria_de_poomsae_sin_inscritos_no_lo_impide(client, scene, db_session):
    for registration in db_session.scalars(select(Registration).where(Registration.category_id == scene["category"])):
        db_session.delete(registration)
    db_session.commit()

    assert client.post(f"/api/v1/tournaments/{scene['tournament']}/finish").status_code == 200
