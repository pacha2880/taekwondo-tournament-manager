"""Tabla «El admin corrige hasta iniciar» de la 0.13.0 (docs/BACKLOG.md): un test por fila."""

import pytest
from sqlalchemy import select

from app.models import Athlete, Category, Gender, Tournament, TournamentStatus

NOT_OPEN = "Las inscripciones no están abiertas"
REGISTRATIONS = "/api/v1/registrations"


def register(client, athlete, category):
    return client.post(REGISTRATIONS, json={"athlete_id": athlete["id"], "category_id": category["id"]})


def change_category(client, registration, category):
    return client.patch(f"{REGISTRATIONS}/{registration['id']}", json={"category_id": category["id"]})


def listed(client, tournament):
    return client.get(REGISTRATIONS, params={"tournament_id": tournament["id"]}).json()


@pytest.fixture()
def other_category(find_category, tournament):
    """La de 41.1–45 kg: el atleta del fixture (40.5 kg) no encaja hasta que se le sube el peso."""
    return find_category(tournament["id"], "male", "Cadete", "41.1–45 kg")


def set_weight_in_db(db_session, athlete, weight_kg):
    """Cambia el peso sin pasar por el PATCH (que no deja dejar a un inscrito fuera de su categoría)."""
    db_session.get(Athlete, athlete["id"]).weight_kg = weight_kg
    db_session.commit()


def festival_category(db_session, tournament):
    return {"id": db_session.scalars(select(Category).where(
        Category.tournament_id == tournament["id"], Category.age_label == "Festival", Category.gender == Gender.MALE
    )).one().id}


def test_caso_1_el_admin_inscribe_en_pesaje_con_las_mismas_reglas_de_encaje(
    client, athlete, category, tournament, set_tournament_status
):
    set_tournament_status(client, tournament["id"], "weigh_in")

    resp = register(client, athlete, category)

    assert resp.status_code == 201
    assert (resp.json()["weigh_in_status"], resp.json()["registered_by_account_id"]) == ("pending", None)
    assert register(client, athlete, category).status_code == 409


def test_caso_1_en_pesaje_lo_que_no_encaja_es_422_y_en_festival_nace_not_required(
    client, db_session, club, athlete, category, tournament, set_tournament_status
):
    set_tournament_status(client, tournament["id"], "weigh_in")
    heavy = {**athlete, "id": client.post("/api/v1/athletes", json={
        "name": "Pesado", "ci": "7777001", "birth_date": "2012-05-01", "gender": "male", "grade": "kup_6", "weight_kg": 60,
        "club_id": club["id"]}).json()["id"]}
    kid = client.post("/api/v1/athletes", json={
        "name": "Chico", "ci": "7777002", "birth_date": "2018-01-01", "gender": "male", "grade": "kup_10", "weight_kg": 25,
        "club_id": club["id"]}).json()

    assert register(client, heavy, category).status_code == 422
    resp = register(client, kid, festival_category(db_session, tournament))
    assert (resp.status_code, resp.json()["weigh_in_status"]) == (201, "not_required")


@pytest.mark.parametrize("weighed", [False, True])
def test_caso_2_el_admin_retira_en_pesaje_con_pesaje_cargado_o_sin_el(
    client, athlete, category, tournament, set_tournament_status, weighed
):
    registration = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    if weighed:
        assert client.post(f"{REGISTRATIONS}/{registration['id']}/weigh-in", json={"weight_kg": 40.5}).status_code == 200

    resp = client.delete(f"{REGISTRATIONS}/{registration['id']}")

    assert resp.status_code == 204
    assert listed(client, tournament) == []
    assert register(client, athlete, category).status_code == 201


@pytest.mark.parametrize("stage", ["registration_open", "weigh_in"])
def test_caso_3_cambiar_de_categoria_reinicia_el_pesaje_y_borra_los_pesos(
    client, db_session, athlete, category, other_category, tournament, set_tournament_status, stage
):
    registration = register(client, athlete, category).json()
    if stage == "weigh_in":
        set_tournament_status(client, tournament["id"], "weigh_in")
        client.post(f"{REGISTRATIONS}/{registration['id']}/weigh-in", json={"weight_kg": 40.5})
    set_weight_in_db(db_session, athlete, 43)

    resp = change_category(client, registration, other_category)

    assert resp.status_code == 200
    body = resp.json()
    assert (body["id"], body["category"]["id"]) == (registration["id"], other_category["id"])
    assert (body["weigh_in_status"], body["first_weight_kg"], body["second_weight_kg"]) == ("pending", None, None)
    assert [r["category"]["id"] for r in listed(client, tournament)] == [other_category["id"]]


def test_caso_3_a_festival_queda_not_required(client, db_session, athlete, category, tournament, set_tournament_status):
    registration = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    client.post(f"{REGISTRATIONS}/{registration['id']}/weigh-in", json={"weight_kg": 40.5})
    row = db_session.get(Athlete, athlete["id"])
    row.birth_date = row.birth_date.replace(year=2018)  # el PATCH no deja dejar a un inscrito fuera de su categoría
    db_session.commit()

    resp = change_category(client, registration, festival_category(db_session, tournament))

    assert (resp.status_code, resp.json()["weigh_in_status"]) == (200, "not_required")
    assert (resp.json()["first_weight_kg"], resp.json()["second_weight_kg"]) == (None, None)


def test_caso_3_misma_categoria_no_cambia_nada(client, athlete, category, tournament, set_tournament_status):
    registration = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    client.post(f"{REGISTRATIONS}/{registration['id']}/weigh-in", json={"weight_kg": 40.5})

    resp = change_category(client, registration, category)

    assert resp.status_code == 200
    assert (resp.json()["weigh_in_status"], resp.json()["first_weight_kg"]) == ("cleared", 40.5)


def test_caso_3_donde_no_encaja_es_422_y_no_cambia_nada(
    client, athlete, category, other_category, tournament, set_tournament_status
):
    registration = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")

    resp = change_category(client, registration, other_category)

    assert resp.status_code == 422
    assert [r["category"]["id"] for r in listed(client, tournament)] == [category["id"]]


def test_caso_3_categoria_de_otro_torneo_es_422_e_inexistentes_404(
    client, athlete, category, tournament, set_tournament_status
):
    registration = register(client, athlete, category).json()
    other = client.post("/api/v1/tournaments", json={"name": "Otra Copa", "date": "2027-03-01", "location": "La Paz"}).json()
    foreign = client.get("/api/v1/categories", params={"tournament_id": other["id"]}).json()[0]
    set_tournament_status(client, tournament["id"], "weigh_in")

    assert change_category(client, registration, foreign).status_code == 422
    assert change_category(client, registration, {"id": 999999}).status_code == 404
    assert change_category(client, {"id": 999999}, category).status_code == 404


def test_caso_4_en_pesaje_un_cambio_que_lo_saca_de_su_categoria_pide_confirmar_y_la_inscripcion_pasa_sola(
    client, athlete, category, other_category, tournament, set_tournament_status
):
    registration = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    url = f"/api/v1/athletes/{athlete['id']}"

    resp = client.patch(url, json={"weight_kg": 43})

    assert resp.status_code == 409
    assert "Este cambio retira al atleta de: " in resp.json()["detail"]
    assert client.get(url).json()["weight_kg"] == 40.5
    assert len(listed(client, tournament)) == 1

    client.post(f"{REGISTRATIONS}/{registration['id']}/weigh-in", json={"weight_kg": 40.5})

    confirmed = client.patch(url, params={"confirm_withdrawal": True}, json={"weight_kg": 43})

    assert confirmed.status_code == 200
    assert confirmed.json()["moved_registrations"] == [{"registration_id": registration["id"], "category_id": other_category["id"]}]
    only = listed(client, tournament)
    assert [(r["id"], r["category"]["id"], r["weigh_in_status"], r["first_weight_kg"]) for r in only] == [
        (registration["id"], other_category["id"], "pending", None)
    ]


def test_caso_4_si_no_encaja_en_ninguna_categoria_se_retira_y_la_respuesta_lo_dice(
    client, athlete, category, tournament, set_tournament_status
):
    registration = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"birth_date": "2040-01-01"})

    assert resp.status_code == 200
    assert (resp.json()["moved_registrations"], resp.json()["withdrawn_category_ids"]) == ([], [category["id"]])
    assert listed(client, tournament) == [] and registration["id"]


def test_caso_4_si_ahora_encaja_en_festival_pasa_a_not_required(client, athlete, category, tournament, set_tournament_status, db_session):
    register(client, athlete, category)
    set_tournament_status(client, tournament["id"], "weigh_in")

    resp = client.patch(
        f"/api/v1/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"birth_date": "2018-01-01"}
    )

    assert resp.status_code == 200
    assert [r["weigh_in_status"] for r in listed(client, tournament)] == ["not_required"]


@pytest.mark.parametrize("change", [{"weight_kg": 41}, {"grade": "kup_7"}, {"name": "Juan P."}])
def test_caso_5_en_pesaje_un_cambio_que_no_lo_saca_de_su_categoria_es_200(
    client, athlete, category, tournament, set_tournament_status, change
):
    register(client, athlete, category)
    set_tournament_status(client, tournament["id"], "weigh_in")

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json=change)

    assert resp.status_code == 200
    assert len(listed(client, tournament)) == 1


@pytest.mark.parametrize("stage", ["in_progress", "finished"])
def test_caso_6_con_el_torneo_iniciado_inscribir_retirar_y_cambiar_de_categoria_es_409(
    client, club, athlete, category, other_category, tournament, set_tournament_status, stage
):
    registration = register(client, athlete, category).json()
    late = client.post("/api/v1/athletes", json={
        "name": "Tarde", "ci": "7777003", "birth_date": "2012-05-01", "gender": "male", "grade": "kup_6", "weight_kg": 40,
        "club_id": club["id"]}).json()
    set_tournament_status(client, tournament["id"], stage)

    assert register(client, late, category).status_code == 409
    assert client.delete(f"{REGISTRATIONS}/{registration['id']}").status_code == 409
    assert change_category(client, registration, other_category).status_code == 409
    assert len(listed(client, tournament)) == 1


def test_caso_6_el_patch_del_atleta_sigue_como_hoy_en_curso_y_finalizado(
    client, athlete, category, tournament, set_tournament_status
):
    register(client, athlete, category)
    set_tournament_status(client, tournament["id"], "in_progress")
    assert client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 50}).status_code == 409
    set_tournament_status(client, tournament["id"], "finished")
    assert client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 50}).status_code == 200
    assert len(listed(client, tournament)) == 1


def test_caso_7_en_draft_inscribir_y_cambiar_de_categoria_es_409(
    client, db_session, athlete, category, other_category, tournament
):
    registration = register(client, athlete, category).json()
    db_session.get(Tournament, tournament["id"]).stored_status = TournamentStatus.DRAFT
    db_session.commit()

    assert (register(client, athlete, other_category).status_code, change_category(client, registration, other_category).status_code) == (409, 409)
    assert change_category(client, registration, other_category).json()["detail"] == NOT_OPEN


def test_caso_8_la_cuenta_en_pesaje_no_inscribe_ni_retira(
    anon_client, client, account_headers, club, category, tournament, set_tournament_status
):
    from tests.account_scene import ACCOUNT, create_my_athlete

    ana = account_headers("uid-ana", email="ana@example.com")
    mine = create_my_athlete(anon_client, ana, club)
    registration = register(client, mine, category).json()
    other_mine = create_my_athlete(anon_client, ana, club, name="Otro", ci="6000009")
    set_tournament_status(client, tournament["id"], "weigh_in")

    enroll = anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json={"athlete_id": other_mine["id"], "category_id": category["id"]})
    withdraw = anon_client.delete(f"{ACCOUNT}/registrations/{registration['id']}", headers=ana)

    assert (enroll.status_code, withdraw.status_code) == (409, 409)
    assert len(listed(client, tournament)) == 1


def test_caso_8_la_cuenta_no_cambia_de_categoria(anon_client, client, account_headers, athlete, category, tournament):
    ana = account_headers("uid-ana", email="ana@example.com")
    registration = register(client, athlete, category).json()

    resp = anon_client.patch(f"{REGISTRATIONS}/{registration['id']}", headers=ana, json={"category_id": category["id"]})

    assert resp.status_code == 403


def test_caso_10_start_sortea_con_las_inscripciones_de_ese_momento_y_despues_todo_se_congela(
    client, club, athlete, category, other_category, tournament, set_tournament_status
):
    first = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    late = client.post("/api/v1/athletes", json={
        "name": "Tardío Fulano", "ci": "7777004", "birth_date": "2012-05-01", "gender": "male", "grade": "kup_6",
        "weight_kg": 39, "club_id": club["id"]}).json()
    assert register(client, late, category).status_code == 201
    set_tournament_status(client, tournament["id"], "in_progress")

    bracket = client.get(f"/api/v1/categories/{category['id']}/bracket")

    assert bracket.status_code == 200
    assert "Tardío Fulano" in bracket.text and "Juan Perez" in bracket.text
    assert client.delete(f"{REGISTRATIONS}/{first['id']}").status_code == 409
    assert change_category(client, first, other_category).status_code == 409
    assert register(client, late, other_category).status_code == 409
