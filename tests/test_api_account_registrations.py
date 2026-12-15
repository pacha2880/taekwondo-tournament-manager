"""Tabla «Inscripción pública» de la 0.13.0 (docs/BACKLOG.md): un test por fila."""

import pytest
from sqlalchemy import select

from app.models import Athlete, Category, Gender, Grade
from tests.account_scene import ACCOUNT, athlete_payload, create_my_athlete, my_account_id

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


def festival_category(db_session, tournament):
    return {"id": db_session.scalars(select(Category).where(
        Category.tournament_id == tournament["id"], Category.age_label == "Festival", Category.gender == Gender.MALE
    )).one().id}


def test_caso_1_la_cuenta_inscribe_a_su_atleta_y_queda_inscrito_al_enviar(anon_client, client, ana, mine, category):
    resp = enroll(anon_client, ana, mine, category)

    assert resp.status_code == 201
    body = resp.json()
    assert (body["athlete"]["id"], body["category"]["id"], body["weigh_in_status"]) == (mine["id"], category["id"], "pending")
    assert body["registered_by_account_id"] == my_account_id(anon_client, ana)
    assert [r["id"] for r in client.get("/api/v1/registrations").json()] == [body["id"]]


def _admin_register(client, athlete, category):
    return client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})


def _account_register(anon_client, headers, athlete, category):
    return enroll(anon_client, headers, athlete, category)


@pytest.mark.parametrize(
    "scenario,status,detail",
    [
        ("not_open", 409, NOT_OPEN),
        ("mismatch", 422, "El peso del atleta es mayor al máximo de la categoría"),
        ("same_category", 409, "El atleta ya está inscrito en esta categoría"),
        ("other_category", 409, "El atleta ya está inscrito en otra categoría de combate de este torneo"),
    ],
)
def test_caso_2_las_reglas_de_post_registrations_valen_igual_para_la_cuenta_y_para_el_admin(
    scenario, status, detail, anon_client, client, db_session, ana, club, tournament, category, find_category, set_tournament_status
):
    """Una sola regla para las dos rutas: mismo código y mismo mensaje con la cuenta que con el admin."""
    outcomes = []
    for route in ("account", "admin"):
        who = create_my_athlete(anon_client, ana, club, name=f"De {route}", ci="5000001" if route == "account" else "5000002")
        register = (lambda a, c: _account_register(anon_client, ana, a, c)) if route == "account" else (lambda a, c: _admin_register(client, a, c))
        target = category
        if scenario == "mismatch":
            who = client.patch(f"/api/v1/athletes/{who['id']}", json={"weight_kg": 50}).json()
        elif scenario == "same_category":
            assert register(who, category).status_code == 201
        elif scenario == "other_category":
            assert register(who, category).status_code == 201
            db_session.get(Athlete, who["id"]).grade = Grade.KUP_5  # el PATCH no deja cambiar el grado con una inscripción que ya no encaja
            db_session.commit()
            target = find_category(tournament["id"], "male", "Cadete", "37.1–41 kg", grade_group="Novatos")
        elif scenario == "not_open":
            set_tournament_status(client, tournament["id"], "in_progress")
        resp = register(who, target)
        outcomes.append((resp.status_code, resp.json()["detail"]))

    assert outcomes == [(status, detail)] * 2


def test_caso_2_en_festival_nace_not_required(anon_client, db_session, ana, club, tournament):
    child = create_my_athlete(anon_client, ana, club, name="Pequeño", ci=None, birth_date="2018-03-01", grade="kup_1", weight_kg=30)

    resp = enroll(anon_client, ana, child, festival_category(db_session, tournament))

    assert (resp.status_code, resp.json()["weigh_in_status"]) == (201, "not_required")


def test_caso_3_atleta_ajeno_o_categoria_inexistente_es_404(anon_client, client, ana, beto, club, category, athlete):
    foreign = create_my_athlete(anon_client, beto, club, ci="6000001")

    for victim in (foreign, athlete, {"id": 999999}):
        resp = enroll(anon_client, ana, victim, category)
        assert (resp.status_code, resp.json()["detail"]) == (404, "Atleta no encontrado")
    mine = create_my_athlete(anon_client, ana, club, ci="6000002")
    resp = enroll(anon_client, ana, mine, {"id": 999999})
    assert (resp.status_code, resp.json()["detail"]) == (404, "Categoría no encontrada")
    assert client.get("/api/v1/registrations").json() == []


def test_caso_4_dos_posts_del_mismo_atleta_dejan_una_sola_inscripcion(anon_client, client, ana, mine, category):
    """La simultaneidad real (bloqueo del torneo) la prueba `tests/chaos/test_concurrent_accounts.py` en Postgres."""
    first, second = enroll(anon_client, ana, mine, category), enroll(anon_client, ana, mine, category)

    assert (first.status_code, second.status_code) == (201, 409)
    assert len(client.get("/api/v1/registrations").json()) == 1


@pytest.mark.parametrize("by", ["account", "organizer"])
def test_caso_5_la_cuenta_retira_a_su_atleta_con_inscripciones_abiertas_aunque_lo_haya_inscrito_el_organizador(
    anon_client, client, ana, mine, category, by
):
    registered = enroll(anon_client, ana, mine, category) if by == "account" else _admin_register(client, mine, category)

    resp = anon_client.delete(f"{ACCOUNT}/registrations/{registered.json()['id']}", headers=ana)

    assert resp.status_code == 204
    assert client.get("/api/v1/registrations").json() == []


@pytest.mark.parametrize("stage", ["weigh_in", "in_progress"])
def test_caso_6_desde_el_pesaje_la_cuenta_ya_no_retira(anon_client, client, ana, mine, category, tournament, set_tournament_status, stage):
    registration = enroll(anon_client, ana, mine, category).json()
    set_tournament_status(client, tournament["id"], stage)

    resp = anon_client.delete(f"{ACCOUNT}/registrations/{registration['id']}", headers=ana)

    assert (resp.status_code, resp.json()["detail"]) == (409, NOT_OPEN)
    assert len(client.get("/api/v1/registrations").json()) == 1


def test_caso_7_retirar_una_inscripcion_ajena_o_inexistente_es_404(anon_client, client, ana, beto, club, category):
    foreign = create_my_athlete(anon_client, beto, club, ci="6000001")
    foreign_registration = enroll(anon_client, beto, foreign, category).json()

    for registration_id in (foreign_registration["id"], 999999):
        resp = anon_client.delete(f"{ACCOUNT}/registrations/{registration_id}", headers=ana)
        assert (resp.status_code, resp.json()["detail"]) == (404, "Inscripción no encontrada")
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


def test_caso_9_el_admin_sigue_inscribiendo_a_cualquiera_y_registered_by_account_id_queda_nulo(anon_client, client, ana, mine, category, athlete):
    with_account = _admin_register(client, mine, category)
    without_account = _admin_register(client, athlete, category)

    assert (with_account.status_code, without_account.status_code) == (201, 201)
    assert with_account.json()["registered_by_account_id"] is None
    assert without_account.json()["registered_by_account_id"] is None
