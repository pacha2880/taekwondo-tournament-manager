"""Tablas «Una cuenta maneja sus atletas» y «Club de una lista» de la 0.13.0 (docs/BACKLOG.md). El número de cada caso
es la fila de la tabla."""

import datetime

import pytest

from tests.account_scene import ACCOUNT, athlete_payload, create_my_athlete, my_account_id

CI_TAKEN = "Ya existe un atleta con ese CI. Pídele al organizador que lo vincule a tu cuenta"
NOT_FOUND = "Atleta no encontrado"


@pytest.fixture()
def ana(account_headers):
    return account_headers("uid-ana", email="ana@example.com")


@pytest.fixture()
def beto(account_headers):
    return account_headers("uid-beto", email="beto@example.com")


def enroll(anon_client, headers, athlete, category):
    resp = anon_client.post(f"{ACCOUNT}/registrations", headers=headers, json={"athlete_id": athlete["id"], "category_id": category["id"]})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_casos_1_3_10_11_12_la_cuenta_crea_y_lista_los_suyos_y_el_admin_ve_y_edita_todos(anon_client, client, ana, beto, club, athlete):
    zoe = create_my_athlete(anon_client, ana, club, name="Zoe", ci="1000001")
    abel = create_my_athlete(anon_client, ana, club, name="Abel", ci="1000002")
    create_my_athlete(anon_client, beto, club, name="De Beto", ci="1000003")
    client.post("/api/v1/athletes", json=athlete_payload(club["id"], name="Sin Cuenta", ci="1000004"))
    ana_id = my_account_id(anon_client, ana)

    # Caso 1: el atleta creado es de la cuenta.
    assert (zoe["account_id"], zoe["similar_athlete_ids"]) == (ana_id, [])
    assert (zoe["name"], zoe["ci"], zoe["club"]["id"]) == ("Zoe", "1000001", club["id"])
    # Casos 3 y 10: la cuenta lista solo los suyos, por nombre y con sus datos; una cuenta tiene varios atletas.
    listed = anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json()
    assert [a["name"] for a in listed] == ["Abel", "Zoe"]
    assert (listed[0]["ci"], listed[0]["birth_date"], listed[0]["weight_kg"]) == ("1000002", "2012-05-01", 40)
    assert abel["account_id"] == ana_id
    # Caso 11: el admin ve y edita todos, con o sin cuenta, y editar no cambia la cuenta.
    accounts_by_name = {a["name"]: a["account_id"] for a in client.get("/api/v1/athletes").json()}
    assert accounts_by_name["Zoe"] == ana_id and accounts_by_name["Juan Perez"] is None and accounts_by_name["Sin Cuenta"] is None
    edited = client.patch(f"/api/v1/athletes/{zoe['id']}", json={"name": "Corregido"})
    assert (edited.status_code, edited.json()["account_id"]) == (200, ana_id)
    # Caso 12: no se borra un atleta, ni la cuenta ni el admin.
    assert anon_client.delete(f"{ACCOUNT}/athletes/{zoe['id']}", headers=ana).status_code == 405
    assert client.delete(f"/api/v1/athletes/{zoe['id']}").status_code == 405


def test_caso_2_un_ci_que_ya_existe_es_409_y_no_crea_nada(anon_client, client, ana, beto, club):
    client.post("/api/v1/athletes", json=athlete_payload(club["id"], name="Del Admin", ci="3000001"))
    create_my_athlete(anon_client, ana, club, name="De Ana", ci="3000002")
    create_my_athlete(anon_client, beto, club, name="De Beto", ci="3000003")

    for ci in ("3000001", "3000002", "3000003"):  # de otro sin cuenta, propio y de otra cuenta
        resp = anon_client.post(f"{ACCOUNT}/athletes", headers=ana, json=athlete_payload(club["id"], name="Otro", ci=ci))
        assert (resp.status_code, resp.json()["detail"]) == (409, CI_TAKEN), ci
    assert sorted(a["name"] for a in client.get("/api/v1/athletes").json()) == ["De Ana", "De Beto", "Del Admin"]


def test_caso_4_el_atleta_ajeno_o_sin_cuenta_es_404_como_si_no_existiera(anon_client, client, ana, beto, club, tournament):
    foreign = [
        create_my_athlete(anon_client, beto, club),
        client.post("/api/v1/athletes", json=athlete_payload(club["id"], name="Sin Cuenta", ci="4000001")).json(),
    ]

    for athlete in foreign:
        url = f"{ACCOUNT}/athletes/{athlete['id']}"
        answers = [
            anon_client.get(url, headers=ana),
            anon_client.patch(url, headers=ana, json={"name": "Robado"}),
            anon_client.get(f"{url}/eligible-categories", headers=ana, params={"tournament_id": tournament["id"]}),
        ]
        assert [(r.status_code, r.json()["detail"]) for r in answers] == [(404, NOT_FOUND)] * 3, athlete["name"]
        assert client.get(f"/api/v1/athletes/{athlete['id']}").json()["name"] == athlete["name"]
    missing = anon_client.get(f"{ACCOUNT}/athletes/999999", headers=ana)
    assert (missing.status_code, missing.json()["detail"]) == (404, NOT_FOUND)


def test_caso_5_y_clubes_2_3_el_patch_cambia_solo_lo_enviado_y_un_ci_repetido_o_un_club_inexistente_falla(anon_client, client, ana, club):
    other_club = client.post("/api/v1/clubs", json={"name": "Otro Dojang"}).json()
    mine = create_my_athlete(anon_client, ana, club)
    create_my_athlete(anon_client, ana, club, name="Hermano", ci="9988776")
    url = f"{ACCOUNT}/athletes/{mine['id']}"

    ok = anon_client.patch(url, headers=ana, json={"name": "Mateo Q."})
    assert ok.status_code == 200
    assert {**ok.json(), "name": mine["name"], "similar_athlete_ids": [], "moved_registrations": [], "withdrawn_category_ids": []} == mine
    taken = anon_client.patch(url, headers=ana, json={"ci": "9988776"})
    assert (taken.status_code, taken.json()["detail"]) == (409, CI_TAKEN)
    assert anon_client.get(url, headers=ana).json()["ci"] == "4455667"
    # Club de una lista: se cambia por otro de la lista; uno inexistente es 404 al crear y al editar.
    moved = anon_client.patch(url, headers=ana, json={"club_id": other_club["id"]})
    assert (moved.status_code, moved.json()["club"]["id"]) == (200, other_club["id"])
    created = anon_client.post(f"{ACCOUNT}/athletes", headers=ana, json=athlete_payload(999, ci="9988777"))
    edited = anon_client.patch(url, headers=ana, json={"club_id": 999})
    assert [(r.status_code, r.json()["detail"]) for r in (created, edited)] == [(404, "Club no encontrado")] * 2


def test_casos_5_7_con_inscripciones_abiertas_el_retiro_se_confirma_y_la_inscripcion_pasa_sola(anon_client, ana, club, category, tournament):
    by_weight = create_my_athlete(anon_client, ana, club)
    by_gender = create_my_athlete(anon_client, ana, club, name="Otro", ci="4455668")
    eligible = f"{ACCOUNT}/athletes/{by_weight['id']}/eligible-categories"
    # Caso 7: las categorías donde encaja un atleta suyo.
    resp = anon_client.get(eligible, headers=ana, params={"tournament_id": tournament["id"]})
    assert (resp.status_code, [c["id"] for c in resp.json()]) == (200, [category["id"]])
    assert anon_client.get(eligible, headers=ana, params={"tournament_id": 999}).status_code == 404

    for mine, change in ((by_weight, {"weight_kg": 50}), (by_gender, {"gender": "female"})):
        enroll(anon_client, ana, mine, category)
        url = f"{ACCOUNT}/athletes/{mine['id']}"
        registrations_of_mine = lambda: [r for r in anon_client.get(f"{ACCOUNT}/registrations", headers=ana).json() if r["athlete"]["id"] == mine["id"]]

        without_confirming = anon_client.patch(url, headers=ana, json=change)

        assert without_confirming.status_code == 409, change
        assert "Este cambio retira al atleta de: Principiantes · Cadete · Masculino · 37.1–41 kg (Copa Nacional)" in without_confirming.json()["detail"]
        assert [r["category"]["id"] for r in registrations_of_mine()] == [category["id"]]
        assert anon_client.patch(url, headers=ana, params={"confirm_withdrawal": True}, json=change).status_code == 200
        [moved] = registrations_of_mine()
        assert moved["category"]["id"] != category["id"], change  # pasó sola a la categoría donde encaja


def test_casos_5_6_desde_el_pesaje_un_cambio_que_lo_saca_es_409_aunque_se_confirme_y_al_finalizar_no_toca_la_inscripcion(
    anon_client, client, ana, club, category, tournament, set_tournament_status
):
    mine = create_my_athlete(anon_client, ana, club)
    enroll(anon_client, ana, mine, category)
    url = f"{ACCOUNT}/athletes/{mine['id']}"
    patch = lambda change: anon_client.patch(url, headers=ana, params={"confirm_withdrawal": True}, json=change)

    set_tournament_status(client, tournament["id"], "weigh_in")
    assert [patch(change).status_code for change in ({"weight_kg": 50}, {"grade": "kup_5"})] == [409, 409]
    set_tournament_status(client, tournament["id"], "in_progress")
    in_progress = patch({"weight_kg": 50})
    assert in_progress.status_code == 409 and "torneo «Copa Nacional»" in in_progress.json()["detail"]
    assert anon_client.get(url, headers=ana).json()["weight_kg"] == 40
    assert len(client.get("/api/v1/registrations", params={"tournament_id": tournament["id"]}).json()) == 1

    set_tournament_status(client, tournament["id"], "finished")
    assert patch({"weight_kg": 50}).status_code == 200
    assert len(anon_client.get(f"{ACCOUNT}/registrations", headers=ana).json()) == 1


def test_casos_8_9_el_admin_vincula_y_desvincula_y_las_inscripciones_no_cambian(anon_client, client, ana, beto, club, athlete, category):
    ana_id, beto_id = my_account_id(anon_client, ana), my_account_id(anon_client, beto)
    url = f"/api/v1/athletes/{athlete['id']}/account"

    linked = client.put(url, json={"account_id": ana_id})
    assert (linked.status_code, linked.json()["account_id"]) == (200, ana_id)
    assert [a["id"] for a in anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json()] == [athlete["id"]]
    moved = client.put(url, json={"account_id": beto_id})
    assert (moved.status_code, moved.json()["account_id"]) == (200, beto_id)
    assert anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json() == []
    assert client.put("/api/v1/athletes/999/account", json={"account_id": ana_id}).status_code == 404
    assert client.put(url, json={"account_id": 999}).status_code == 404

    mine = create_my_athlete(anon_client, ana, club)
    enroll(anon_client, ana, mine, category)
    unlinked = client.delete(f"/api/v1/athletes/{mine['id']}/account")
    assert (unlinked.status_code, unlinked.json()["account_id"]) == (200, None)
    assert anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json() == []
    assert len(client.get("/api/v1/registrations").json()) == 1
    assert client.delete("/api/v1/athletes/999/account").status_code == 404


def test_clubes_1_4_5_la_lista_es_publica_y_una_cuenta_no_crea_clubes_ni_los_escribe_a_mano(anon_client, ana, club):
    resp = anon_client.get("/api/v1/clubs")
    assert (resp.status_code, [c["id"] for c in resp.json()]) == (200, [club["id"]])

    created = anon_client.post("/api/v1/clubs", headers=ana, json={"name": "Mi Club"})
    edited = anon_client.patch(f"/api/v1/clubs/{club['id']}", headers=ana, json={"name": "Renombrado"})
    assert (created.status_code, edited.status_code) == (403, 403)
    payload = athlete_payload(None)
    del payload["club_id"]
    assert anon_client.post(f"{ACCOUNT}/athletes", headers=ana, json={**payload, "club": "Club Inventado"}).status_code == 422
    assert [c["name"] for c in anon_client.get("/api/v1/clubs").json()] == [club["name"]]


def test_una_cuenta_puede_tener_hasta_200_atletas(anon_client, db_session, ana, club):
    from app.models import Athlete

    account_id = my_account_id(anon_client, ana)
    for number in range(200):
        db_session.add(Athlete(name=f"Alumno {number}", birth_date=datetime.date(2012, 5, 1), gender="male", grade="kup_6", weight_kg=40, club_id=club["id"], account_id=account_id))
    db_session.commit()

    resp = anon_client.post(f"{ACCOUNT}/athletes", headers=ana, json=athlete_payload(club["id"]))

    assert (resp.status_code, resp.json()["detail"]) == (422, "Una cuenta puede tener hasta 200 atletas")
    assert len(anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json()) == 200


def test_un_torneo_en_preparacion_no_existe_para_la_cuenta(anon_client, ana, club, draft_tournament, find_category):
    mine = create_my_athlete(anon_client, ana, club)
    category = find_category(draft_tournament["id"], "male", "Cadete", "37.1–41 kg")

    eligible = anon_client.get(f"{ACCOUNT}/athletes/{mine['id']}/eligible-categories", headers=ana, params={"tournament_id": draft_tournament["id"]})
    registered = anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json={"athlete_id": mine["id"], "category_id": category["id"]})

    assert (eligible.status_code, eligible.json()["detail"]) == (404, "Torneo no encontrado")
    assert (registered.status_code, registered.json()["detail"]) == (404, "Categoría no encontrada")
