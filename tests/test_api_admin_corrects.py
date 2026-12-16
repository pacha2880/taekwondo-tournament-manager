"""Tabla «El admin corrige hasta iniciar» de la 0.13.0 (docs/BACKLOG.md). El número de cada caso es la fila de la tabla."""

import pytest
from sqlalchemy import select

from app.models import Athlete, Category, Gender, Tournament, TournamentStatus
from tests.account_scene import ACCOUNT, create_my_athlete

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


def new_athlete(client, club, name, ci, **overrides):
    return client.post("/api/v1/athletes", json={
        "name": name, "ci": ci, "birth_date": "2012-05-01", "gender": "male", "grade": "kup_6", "weight_kg": 40,
        "club_id": club["id"], **overrides}).json()


def weigh(client, registration, weight_kg):
    assert client.post(f"{REGISTRATIONS}/{registration['id']}/weigh-in", json={"weight_kg": weight_kg}).status_code == 200


def test_caso_1_el_admin_inscribe_en_pesaje_con_las_mismas_reglas_de_encaje(
    client, db_session, club, athlete, category, tournament, set_tournament_status
):
    set_tournament_status(client, tournament["id"], "weigh_in")

    resp = register(client, athlete, category)

    assert resp.status_code == 201
    assert (resp.json()["weigh_in_status"], resp.json()["registered_by_account_id"]) == ("pending", None)
    assert register(client, athlete, category).status_code == 409
    assert register(client, new_athlete(client, club, "Pesado", "7777001", weight_kg=60), category).status_code == 422
    kid = new_athlete(client, club, "Chico", "7777002", birth_date="2018-01-01", grade="kup_10", weight_kg=25)
    resp = register(client, kid, festival_category(db_session, tournament))
    assert (resp.status_code, resp.json()["weigh_in_status"]) == (201, "not_required")


def test_caso_2_el_admin_retira_en_pesaje_con_pesaje_cargado_o_sin_el(client, club, athlete, category, tournament, set_tournament_status):
    unweighed = register(client, athlete, category).json()
    weighed = register(client, new_athlete(client, club, "Pesado Ya", "7777005"), category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    weigh(client, weighed, 40)

    for registration in (unweighed, weighed):
        assert client.delete(f"{REGISTRATIONS}/{registration['id']}").status_code == 204
    assert listed(client, tournament) == []
    assert register(client, athlete, category).status_code == 201


def test_caso_3_cambiar_de_categoria_reinicia_el_pesaje_y_borra_los_pesos_y_solo_a_una_donde_encaja(
    client, db_session, athlete, category, other_category, tournament, set_tournament_status
):
    registration = register(client, athlete, category).json()
    # Con inscripciones abiertas.
    set_weight_in_db(db_session, athlete, 43)
    resp = change_category(client, registration, other_category)
    assert (resp.status_code, resp.json()["category"]["id"], resp.json()["weigh_in_status"]) == (200, other_category["id"], "pending")
    set_weight_in_db(db_session, athlete, 40.5)
    assert change_category(client, registration, category).status_code == 200

    set_tournament_status(client, tournament["id"], "weigh_in")
    weigh(client, registration, 40.5)
    # A la misma categoría no cambia nada.
    same = change_category(client, registration, category)
    assert (same.status_code, same.json()["weigh_in_status"], same.json()["first_weight_kg"]) == (200, "cleared", 40.5)
    # Donde no encaja, o en otro torneo, es 422; lo que no existe, 404. Nada cambia.
    other = client.post("/api/v1/tournaments", json={"name": "Otra Copa", "date": "2027-03-01", "location": "La Paz"}).json()
    foreign = client.get("/api/v1/categories", params={"tournament_id": other["id"]}).json()[0]
    assert change_category(client, registration, other_category).status_code == 422
    assert change_category(client, registration, foreign).status_code == 422
    assert change_category(client, registration, {"id": 999999}).status_code == 404
    assert change_category(client, {"id": 999999}, category).status_code == 404
    assert [r["category"]["id"] for r in listed(client, tournament)] == [category["id"]]

    set_weight_in_db(db_session, athlete, 43)
    resp = change_category(client, registration, other_category)
    assert resp.status_code == 200
    body = resp.json()
    assert (body["id"], body["category"]["id"]) == (registration["id"], other_category["id"])
    assert (body["weigh_in_status"], body["first_weight_kg"], body["second_weight_kg"]) == ("pending", None, None)
    assert [r["category"]["id"] for r in listed(client, tournament)] == [other_category["id"]]

    # A Festival queda `not_required`, sin pesos.
    weigh(client, registration, 43)
    row = db_session.get(Athlete, athlete["id"])
    row.birth_date = row.birth_date.replace(year=2018)  # el PATCH no deja dejar a un inscrito fuera de su categoría
    db_session.commit()
    resp = change_category(client, registration, festival_category(db_session, tournament))
    assert (resp.status_code, resp.json()["weigh_in_status"]) == (200, "not_required")
    assert (resp.json()["first_weight_kg"], resp.json()["second_weight_kg"]) == (None, None)


def test_casos_4_4b_5_en_pesaje_un_cambio_que_no_lo_saca_es_200_y_uno_que_lo_saca_pide_confirmar_y_la_inscripcion_pasa_sola(
    client, athlete, category, other_category, tournament, set_tournament_status
):
    registration = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    url = f"/api/v1/athletes/{athlete['id']}"

    for change in ({"weight_kg": 41}, {"grade": "kup_7"}, {"name": "Juan P."}):  # caso 5: no lo saca de su categoría
        assert client.patch(url, json=change).status_code == 200, change
    assert len(listed(client, tournament)) == 1

    resp = client.patch(url, json={"weight_kg": 43})
    assert resp.status_code == 409
    assert "Este cambio retira al atleta de: " in resp.json()["detail"]
    assert client.get(url).json()["weight_kg"] == 41
    assert len(listed(client, tournament)) == 1

    weigh(client, registration, 41)
    confirmed = client.patch(url, params={"confirm_withdrawal": True}, json={"weight_kg": 43})

    assert confirmed.status_code == 200
    assert confirmed.json()["moved_registrations"] == [{"registration_id": registration["id"], "category_id": other_category["id"]}]
    assert [(r["id"], r["category"]["id"], r["weigh_in_status"], r["first_weight_kg"]) for r in listed(client, tournament)] == [
        (registration["id"], other_category["id"], "pending", None)
    ]


def test_casos_4b_4c_si_ahora_encaja_en_festival_pasa_a_not_required_y_si_no_encaja_en_ninguna_se_retira(
    client, club, athlete, category, tournament, set_tournament_status
):
    register(client, athlete, category)
    younger = new_athlete(client, club, "Otro", "7777006")
    register(client, younger, category)
    set_tournament_status(client, tournament["id"], "weigh_in")

    nowhere = client.patch(f"/api/v1/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"birth_date": "2040-01-01"})
    festival = client.patch(f"/api/v1/athletes/{younger['id']}", params={"confirm_withdrawal": True}, json={"birth_date": "2018-01-01"})

    assert nowhere.status_code == 200
    assert (nowhere.json()["moved_registrations"], nowhere.json()["withdrawn_category_ids"]) == ([], [category["id"]])
    assert festival.status_code == 200
    assert [(r["athlete"]["id"], r["weigh_in_status"]) for r in listed(client, tournament)] == [(younger["id"], "not_required")]


def test_casos_6_10_start_sortea_con_las_inscripciones_de_ese_momento_y_despues_todo_se_congela(
    client, club, athlete, category, other_category, tournament, set_tournament_status, score_rounds
):
    first = register(client, athlete, category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    late = new_athlete(client, club, "Tardío Fulano", "7777004", weight_kg=39)
    assert register(client, late, category).status_code == 201
    too_late = new_athlete(client, club, "Tarde", "7777003")
    set_tournament_status(client, tournament["id"], "in_progress")

    bracket = client.get(f"/api/v1/categories/{category['id']}/bracket")
    assert bracket.status_code == 200
    assert "Tardío Fulano" in bracket.text and "Juan Perez" in bracket.text
    assert register(client, late, other_category).status_code == 409
    for stage in ("in_progress", "finished"):
        if stage == "finished":
            [final] = bracket.json()["matches"]
            score_rounds(client, final["id"], (10, 0), (10, 0))
        set_tournament_status(client, tournament["id"], stage)
        assert register(client, too_late, category).status_code == 409, stage
        assert client.delete(f"{REGISTRATIONS}/{first['id']}").status_code == 409, stage
        assert change_category(client, first, other_category).status_code == 409, stage
        assert len(listed(client, tournament)) == 2
        # El PATCH del atleta sigue como antes: en curso, 409 si lo saca de su categoría; finalizado, 200.
        assert client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 50}).status_code == (409 if stage == "in_progress" else 200)


def test_caso_7_en_draft_inscribir_y_cambiar_de_categoria_es_409(
    client, db_session, athlete, category, other_category, tournament
):
    registration = register(client, athlete, category).json()
    db_session.get(Tournament, tournament["id"]).stored_status = TournamentStatus.DRAFT
    db_session.commit()

    assert (register(client, athlete, other_category).status_code, change_category(client, registration, other_category).status_code) == (409, 409)
    assert change_category(client, registration, other_category).json()["detail"] == NOT_OPEN


def test_caso_8_la_cuenta_no_cambia_de_categoria_y_en_pesaje_no_inscribe_ni_retira(
    anon_client, client, account_headers, club, category, tournament, set_tournament_status
):
    ana = account_headers("uid-ana", email="ana@example.com")
    mine = create_my_athlete(anon_client, ana, club)
    registration = register(client, mine, category).json()
    other_mine = create_my_athlete(anon_client, ana, club, name="Otro", ci="6000009")
    assert anon_client.patch(f"{REGISTRATIONS}/{registration['id']}", headers=ana, json={"category_id": category["id"]}).status_code == 403
    set_tournament_status(client, tournament["id"], "weigh_in")

    enroll = anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json={"athlete_id": other_mine["id"], "category_id": category["id"]})
    withdraw = anon_client.delete(f"{ACCOUNT}/registrations/{registration['id']}", headers=ana)

    assert (enroll.status_code, withdraw.status_code) == (409, 409)
    assert len(listed(client, tournament)) == 1
