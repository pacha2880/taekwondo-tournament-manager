"""Tablas «Una cuenta maneja sus atletas» y «Club de una lista» de la 0.13.0 (docs/BACKLOG.md): un test por fila."""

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


def test_caso_1_la_cuenta_crea_un_atleta_suyo(anon_client, ana, club):
    athlete = create_my_athlete(anon_client, ana, club)

    assert athlete["account_id"] == my_account_id(anon_client, ana)
    assert athlete["similar_athlete_ids"] == []
    assert (athlete["name"], athlete["ci"], athlete["club"]["id"]) == ("Mateo Quispe", "4455667", club["id"])


@pytest.mark.parametrize("owner", ["admin", "ana", "beto"])
def test_caso_2_un_ci_que_ya_existe_es_409_y_no_crea_nada(anon_client, client, ana, beto, club, owner):
    if owner == "admin":
        client.post("/api/v1/athletes", json=athlete_payload(club["id"]))
    else:
        create_my_athlete(anon_client, {"ana": ana, "beto": beto}[owner], club)

    resp = anon_client.post(f"{ACCOUNT}/athletes", headers=ana, json=athlete_payload(club["id"], name="Otro"))

    assert (resp.status_code, resp.json()["detail"]) == (409, CI_TAKEN)
    assert [a["name"] for a in client.get("/api/v1/athletes").json()] == ["Mateo Quispe"]


def test_caso_3_la_cuenta_lista_solo_sus_atletas_por_nombre_con_sus_datos(anon_client, client, ana, beto, club):
    create_my_athlete(anon_client, ana, club, name="Zoe", ci="1000001")
    create_my_athlete(anon_client, ana, club, name="Abel", ci="1000002")
    create_my_athlete(anon_client, beto, club, name="De Beto", ci="1000003")
    client.post("/api/v1/athletes", json=athlete_payload(club["id"], name="Sin Cuenta", ci="1000004"))

    listed = anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json()

    assert [a["name"] for a in listed] == ["Abel", "Zoe"]
    assert (listed[0]["ci"], listed[0]["birth_date"], listed[0]["weight_kg"]) == ("1000002", "2012-05-01", 40)


@pytest.mark.parametrize("owner", ["beto", "nadie"])
def test_caso_4_el_atleta_ajeno_o_sin_cuenta_es_404_como_si_no_existiera(anon_client, client, ana, beto, club, tournament, owner):
    if owner == "beto":
        foreign = create_my_athlete(anon_client, beto, club)
    else:
        foreign = client.post("/api/v1/athletes", json=athlete_payload(club["id"])).json()
    url = f"{ACCOUNT}/athletes/{foreign['id']}"

    answers = [
        anon_client.get(url, headers=ana),
        anon_client.patch(url, headers=ana, json={"name": "Robado"}),
        anon_client.get(f"{url}/eligible-categories", headers=ana, params={"tournament_id": tournament["id"]}),
        anon_client.get(f"{ACCOUNT}/athletes/999999", headers=ana),
    ]

    assert [(r.status_code, r.json()["detail"]) for r in answers] == [(404, NOT_FOUND)] * 4
    assert client.get(f"/api/v1/athletes/{foreign['id']}").json()["name"] == "Mateo Quispe"


def test_caso_5_el_patch_cambia_solo_los_campos_enviados_y_un_ci_repetido_es_409(anon_client, ana, club):
    mine = create_my_athlete(anon_client, ana, club)
    create_my_athlete(anon_client, ana, club, name="Hermano", ci="9988776")
    url = f"{ACCOUNT}/athletes/{mine['id']}"

    ok = anon_client.patch(url, headers=ana, json={"name": "Mateo Q."})
    taken = anon_client.patch(url, headers=ana, json={"ci": "9988776"})

    assert ok.status_code == 200
    assert {**ok.json(), "name": mine["name"], "similar_athlete_ids": [], "moved_registrations": [], "withdrawn_category_ids": []} == mine
    assert (taken.status_code, taken.json()["detail"]) == (409, CI_TAKEN)
    assert anon_client.get(url, headers=ana).json()["ci"] == "4455667"


@pytest.mark.parametrize("change", [{"weight_kg": 50}, {"gender": "female"}])
def test_caso_5_con_inscripciones_abiertas_el_retiro_se_confirma(anon_client, ana, club, category, change):
    mine = create_my_athlete(anon_client, ana, club)
    registration = {"athlete_id": mine["id"], "category_id": category["id"]}
    assert anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json=registration).status_code == 201
    url = f"{ACCOUNT}/athletes/{mine['id']}"

    without_confirming = anon_client.patch(url, headers=ana, json=change)

    assert without_confirming.status_code == 409
    assert "Este cambio retira al atleta de: Principiantes · Cadete · Masculino · 37.1–41 kg (Copa Nacional)" in without_confirming.json()["detail"]
    assert len(anon_client.get(f"{ACCOUNT}/registrations", headers=ana).json()) == 1
    confirmed = anon_client.patch(url, headers=ana, params={"confirm_withdrawal": True}, json=change)
    assert confirmed.status_code == 200
    moved = anon_client.get(f"{ACCOUNT}/registrations", headers=ana).json()
    assert len(moved) == 1 and moved[0]["category"]["id"] != category["id"]  # pasó sola a la categoría donde encaja


def test_caso_5_en_un_torneo_en_curso_que_deja_de_encajar_es_409(anon_client, client, ana, club, category, tournament, set_tournament_status):
    mine = create_my_athlete(anon_client, ana, club)
    anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json={"athlete_id": mine["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "in_progress")

    resp = anon_client.patch(f"{ACCOUNT}/athletes/{mine['id']}", headers=ana, params={"confirm_withdrawal": True}, json={"weight_kg": 50})

    assert resp.status_code == 409
    assert "torneo «Copa Nacional»" in resp.json()["detail"]
    assert anon_client.get(f"{ACCOUNT}/athletes/{mine['id']}", headers=ana).json()["weight_kg"] == 40


def test_caso_5_en_un_torneo_finalizado_no_toca_la_inscripcion(anon_client, client, ana, club, category, tournament, set_tournament_status):
    mine = create_my_athlete(anon_client, ana, club)
    anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json={"athlete_id": mine["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "finished")

    resp = anon_client.patch(f"{ACCOUNT}/athletes/{mine['id']}", headers=ana, params={"confirm_withdrawal": True}, json={"weight_kg": 50})

    assert resp.status_code == 200
    assert len(anon_client.get(f"{ACCOUNT}/registrations", headers=ana).json()) == 1


@pytest.mark.parametrize("change", [{"weight_kg": 50}, {"grade": "kup_5"}])
def test_caso_6_en_pesaje_un_cambio_que_lo_saca_de_su_categoria_es_409_aunque_se_confirme(
    anon_client, client, ana, club, category, tournament, set_tournament_status, change
):
    mine = create_my_athlete(anon_client, ana, club)
    anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json={"athlete_id": mine["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "weigh_in")
    url = f"{ACCOUNT}/athletes/{mine['id']}"

    resp = anon_client.patch(url, headers=ana, params={"confirm_withdrawal": True}, json=change)

    assert resp.status_code == 409
    assert anon_client.get(url, headers=ana).json()["weight_kg"] == 40
    assert len(client.get("/api/v1/registrations", params={"tournament_id": tournament["id"]}).json()) == 1


def test_caso_7_las_categorias_donde_encaja_un_atleta_suyo(anon_client, ana, club, category, tournament):
    mine = create_my_athlete(anon_client, ana, club)

    resp = anon_client.get(f"{ACCOUNT}/athletes/{mine['id']}/eligible-categories", headers=ana, params={"tournament_id": tournament["id"]})

    assert resp.status_code == 200
    assert [c["id"] for c in resp.json() if c["discipline"] == "sparring"] == [category["id"]]
    assert [c["discipline"] for c in resp.json()].count("poomsae") == 1
    assert anon_client.get(f"{ACCOUNT}/athletes/{mine['id']}/eligible-categories", headers=ana, params={"tournament_id": 999}).status_code == 404


def test_caso_8_el_admin_vincula_un_atleta_a_una_cuenta(anon_client, client, ana, beto, club, athlete):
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


def test_caso_9_el_admin_desvincula_y_las_inscripciones_no_cambian(anon_client, client, ana, club, category):
    mine = create_my_athlete(anon_client, ana, club)
    anon_client.post(f"{ACCOUNT}/registrations", headers=ana, json={"athlete_id": mine["id"], "category_id": category["id"]})

    resp = client.delete(f"/api/v1/athletes/{mine['id']}/account")

    assert (resp.status_code, resp.json()["account_id"]) == (200, None)
    assert anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json() == []
    assert len(client.get("/api/v1/registrations").json()) == 1
    assert client.delete("/api/v1/athletes/999/account").status_code == 404


def test_caso_10_un_atleta_tiene_a_lo_sumo_una_cuenta_y_una_cuenta_varios_atletas(anon_client, client, ana, club):
    first = create_my_athlete(anon_client, ana, club, name="Uno", ci="2000001")
    second = create_my_athlete(anon_client, ana, club, name="Dos", ci="2000002")

    assert [a["name"] for a in anon_client.get(f"{ACCOUNT}/athletes", headers=ana).json()] == ["Dos", "Uno"]
    assert {first["account_id"], second["account_id"]} == {my_account_id(anon_client, ana)}
    assert client.get(f"/api/v1/athletes/{first['id']}").json()["account_id"] == first["account_id"]


def test_caso_11_el_admin_ve_y_edita_todos_con_o_sin_cuenta(anon_client, client, ana, club, athlete):
    mine = create_my_athlete(anon_client, ana, club)

    listed = {a["name"]: a["account_id"] for a in client.get("/api/v1/athletes").json()}
    edited = client.patch(f"/api/v1/athletes/{mine['id']}", json={"name": "Corregido"})

    assert listed == {"Juan Perez": None, "Mateo Quispe": mine["account_id"]}
    assert (edited.status_code, edited.json()["account_id"]) == (200, mine["account_id"])
    assert client.get(f"/api/v1/athletes/{athlete['id']}").json()["account_id"] is None


def test_caso_12_no_se_borra_un_atleta_ni_la_cuenta_ni_el_admin(anon_client, client, ana, club):
    mine = create_my_athlete(anon_client, ana, club)

    assert anon_client.delete(f"{ACCOUNT}/athletes/{mine['id']}", headers=ana).status_code == 405
    assert client.delete(f"/api/v1/athletes/{mine['id']}").status_code == 405


# --- Club de una lista


def test_club_caso_1_la_lista_de_clubes_es_publica(anon_client, club):
    resp = anon_client.get("/api/v1/clubs")

    assert (resp.status_code, [c["id"] for c in resp.json()]) == (200, [club["id"]])


def test_club_caso_2_la_cuenta_crea_y_edita_un_atleta_con_un_club_de_la_lista(anon_client, client, ana, club):
    other = client.post("/api/v1/clubs", json={"name": "Otro Dojang"}).json()
    mine = create_my_athlete(anon_client, ana, club)

    resp = anon_client.patch(f"{ACCOUNT}/athletes/{mine['id']}", headers=ana, json={"club_id": other["id"]})

    assert (resp.status_code, resp.json()["club"]["id"]) == (200, other["id"])


def test_club_caso_3_un_club_inexistente_es_404(anon_client, ana, club):
    created = anon_client.post(f"{ACCOUNT}/athletes", headers=ana, json=athlete_payload(999))
    mine = create_my_athlete(anon_client, ana, club)
    edited = anon_client.patch(f"{ACCOUNT}/athletes/{mine['id']}", headers=ana, json={"club_id": 999})

    assert [(r.status_code, r.json()["detail"]) for r in (created, edited)] == [(404, "Club no encontrado")] * 2


def test_club_caso_4_un_token_de_cuenta_no_crea_ni_edita_clubes(anon_client, ana, club):
    created = anon_client.post("/api/v1/clubs", headers=ana, json={"name": "Mi Club"})
    edited = anon_client.patch(f"/api/v1/clubs/{club['id']}", headers=ana, json={"name": "Renombrado"})

    assert (created.status_code, edited.status_code) == (403, 403)
    assert [c["name"] for c in anon_client.get("/api/v1/clubs").json()] == [club["name"]]


def test_club_caso_5_un_club_escrito_a_mano_no_existe(anon_client, ana):
    payload = athlete_payload(None)
    del payload["club_id"]

    resp = anon_client.post(f"{ACCOUNT}/athletes", headers=ana, json={**payload, "club": "Club Inventado"})

    assert resp.status_code == 422
    assert anon_client.get("/api/v1/clubs").json() == []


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
