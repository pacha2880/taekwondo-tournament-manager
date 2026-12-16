"""Tabla «Inscripción pública» de la 0.13.0 (docs/BACKLOG.md). El número de cada caso es la fila de la tabla."""

import pytest
from sqlalchemy import select

from app.models import Athlete, Category, Gender, Grade
from tests.account_scene import ACCOUNT, create_my_athlete, my_account_id

NOT_OPEN = "Las inscripciones no están abiertas"


@pytest.fixture()
def ana(account_headers):
    return account_headers("uid-ana", email="ana@example.com")


@pytest.fixture()
def beto(account_headers):
    return account_headers("uid-beto", email="beto@example.com")


@pytest.fixture()
def mine(anon_client, ana, club):
    return create_my_athlete(anon_client, ana, club)


def enroll(anon_client, headers, athlete, category):
    return anon_client.post(f"{ACCOUNT}/registrations", headers=headers, json={"athlete_id": athlete["id"], "category_id": category["id"]})


def admin_register(client, athlete, category):
    return client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})


def festival_category(db_session, tournament):
    return {"id": db_session.scalars(select(Category).where(
        Category.tournament_id == tournament["id"], Category.age_label == "Festival", Category.gender == Gender.MALE
    )).one().id}


def test_casos_1_4_9_la_cuenta_inscribe_a_su_atleta_una_vez_y_el_admin_sigue_inscribiendo_a_cualquiera(
    anon_client, client, ana, club, mine, category, athlete
):
    resp = enroll(anon_client, ana, mine, category)

    assert resp.status_code == 201
    body = resp.json()
    assert (body["athlete"]["id"], body["category"]["id"], body["weigh_in_status"]) == (mine["id"], category["id"], "pending")
    assert body["registered_by_account_id"] == my_account_id(anon_client, ana)
    # Caso 4: el segundo POST del mismo atleta no deja otra inscripción (la simultaneidad real con el bloqueo del torneo
    # la prueba `tests/chaos/test_concurrent_accounts.py` en Postgres).
    assert enroll(anon_client, ana, mine, category).status_code == 409
    assert [r["id"] for r in client.get("/api/v1/registrations").json()] == [body["id"]]
    # Caso 9: el admin inscribe a un atleta con cuenta y a uno sin cuenta; `registered_by_account_id` queda nulo.
    with_account = admin_register(client, create_my_athlete(anon_client, ana, club, name="Otro", ci="5000009"), category)
    without_account = admin_register(client, athlete, category)
    assert (with_account.status_code, without_account.status_code) == (201, 201)
    assert with_account.json()["registered_by_account_id"] is None
    assert without_account.json()["registered_by_account_id"] is None


def test_caso_2_las_reglas_de_post_registrations_valen_igual_para_la_cuenta_y_para_el_admin(
    anon_client, client, db_session, ana, club, tournament, category, find_category, set_tournament_status
):
    """Una sola regla para las dos rutas: mismo código y mismo mensaje con la cuenta que con el admin."""
    expected = {
        "mismatch": (422, "El peso del atleta es mayor al máximo de la categoría"),
        "same_category": (409, "El atleta ya está inscrito en esta categoría"),
        "other_category": (409, "El atleta ya está inscrito en otra categoría de este torneo"),
        "not_open": (409, NOT_OPEN),  # al final: deja el torneo en curso
    }
    novatos = find_category(tournament["id"], "male", "Cadete", "37.1–41 kg", grade_group="Novatos")
    routes = {"account": lambda a, c: enroll(anon_client, ana, a, c), "admin": lambda a, c: admin_register(client, a, c)}
    ci = iter(range(5000001, 5000100))
    outcomes = {}

    # En Festival la inscripción de la cuenta nace `not_required`.
    child = create_my_athlete(anon_client, ana, club, name="Pequeño", ci=None, birth_date="2018-03-01", grade="kup_1", weight_kg=30)
    resp = enroll(anon_client, ana, child, festival_category(db_session, tournament))
    assert (resp.status_code, resp.json()["weigh_in_status"]) == (201, "not_required")

    for scenario in expected:
        if scenario == "not_open":
            set_tournament_status(client, tournament["id"], "in_progress")
        for route, register in routes.items():
            who = create_my_athlete(anon_client, ana, club, name=f"{scenario} {route}", ci=str(next(ci)))
            target = category
            if scenario == "mismatch":
                who = client.patch(f"/api/v1/athletes/{who['id']}", json={"weight_kg": 50}).json()
            elif scenario == "same_category":
                assert register(who, category).status_code == 201
            elif scenario == "other_category":
                assert register(who, category).status_code == 201
                db_session.get(Athlete, who["id"]).grade = Grade.KUP_5  # el PATCH no deja cambiar el grado con una inscripción que ya no encaja
                db_session.commit()
                target = novatos
            resp = register(who, target)
            outcomes.setdefault(scenario, []).append((resp.status_code, resp.json()["detail"]))

    assert outcomes == {scenario: [result] * 2 for scenario, result in expected.items()}


def test_casos_3_7_un_atleta_o_una_inscripcion_ajena_o_inexistente_es_404(anon_client, client, ana, beto, club, category, athlete):
    foreign = create_my_athlete(anon_client, beto, club, ci="6000001")
    foreign_registration = enroll(anon_client, beto, foreign, category).json()

    for victim in (foreign, athlete, {"id": 999999}):
        resp = enroll(anon_client, ana, victim, category)
        assert (resp.status_code, resp.json()["detail"]) == (404, "Atleta no encontrado"), victim["id"]
    mine = create_my_athlete(anon_client, ana, club, ci="6000002")
    resp = enroll(anon_client, ana, mine, {"id": 999999})
    assert (resp.status_code, resp.json()["detail"]) == (404, "Categoría no encontrada")
    for registration_id in (foreign_registration["id"], 999999):
        resp = anon_client.delete(f"{ACCOUNT}/registrations/{registration_id}", headers=ana)
        assert (resp.status_code, resp.json()["detail"]) == (404, "Inscripción no encontrada"), registration_id
    assert [r["id"] for r in client.get("/api/v1/registrations").json()] == [foreign_registration["id"]]


def test_casos_5_6_la_cuenta_retira_con_inscripciones_abiertas_aunque_inscribiera_el_organizador_y_desde_el_pesaje_ya_no(
    anon_client, client, ana, club, mine, category, tournament, set_tournament_status
):
    by_account = enroll(anon_client, ana, mine, category).json()
    by_organizer = admin_register(client, create_my_athlete(anon_client, ana, club, name="Otro", ci="6000003"), category).json()

    for registration in (by_account, by_organizer):
        assert anon_client.delete(f"{ACCOUNT}/registrations/{registration['id']}", headers=ana).status_code == 204
    assert client.get("/api/v1/registrations").json() == []

    registration = enroll(anon_client, ana, mine, category).json()
    for stage in ("weigh_in", "in_progress"):
        set_tournament_status(client, tournament["id"], stage)
        resp = anon_client.delete(f"{ACCOUNT}/registrations/{registration['id']}", headers=ana)
        assert (resp.status_code, resp.json()["detail"]) == (409, NOT_OPEN), stage
    assert len(client.get("/api/v1/registrations").json()) == 1


def test_caso_8_la_cuenta_lista_las_inscripciones_de_sus_atletas_en_orden_con_sus_pesos(
    anon_client, client, ana, beto, club, tournament, category, db_session
):
    first = create_my_athlete(anon_client, ana, club, name="Primero", ci="7000001")
    second = create_my_athlete(anon_client, ana, club, name="Segundo", ci="7000002", birth_date="2018-03-01", grade="kup_1", weight_kg=30)
    other = create_my_athlete(anon_client, beto, club, name="De Beto", ci="7000003")
    enroll(anon_client, ana, first, category)
    enroll(anon_client, ana, second, festival_category(db_session, tournament))
    enroll(anon_client, beto, other, category)
    other_tournament = client.post("/api/v1/tournaments", json={"name": "Otra Copa", "date": "2027-03-01", "location": "La Paz"}).json()

    listed = anon_client.get(f"{ACCOUNT}/registrations", headers=ana).json()
    filtered = anon_client.get(f"{ACCOUNT}/registrations", headers=ana, params={"tournament_id": other_tournament["id"]}).json()

    assert [r["athlete"]["name"] for r in listed] == ["Primero", "Segundo"]
    assert {"first_weight_kg", "second_weight_kg", "weigh_in_status", "registered_by_account_id"} <= set(listed[0])
    assert listed[0]["athlete"]["weight_kg"] == 40
    assert filtered == []
    assert len(anon_client.get(f"{ACCOUNT}/registrations", headers=ana, params={"tournament_id": tournament["id"]}).json()) == 2
