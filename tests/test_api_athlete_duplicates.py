"""Tabla «Duplicados sin CI» de la 0.13.0 (docs/BACKLOG.md), por `/account/athletes`: el nombre de cada test dice qué filas
cubre."""

import pytest

from app.services.athlete_duplicates import normalized_name
from tests.account_scene import ACCOUNT, create_my_athlete


@pytest.fixture()
def ana(account_headers):
    return account_headers("uid-ana", email="ana@example.com")


def test_caso_1_y_6_un_atleta_parecido_se_guarda_igual_y_avisa_con_un_id_que_la_cuenta_no_puede_ver(
    anon_client, client, ana, club, athlete
):
    twin = create_my_athlete(anon_client, ana, club, name="  JUAN  pérez", ci=None, birth_date="2012-05-01")

    assert normalized_name("  JOSÉ   Pérez ") == normalized_name("jose perez") == "jose perez"
    assert twin["similar_athlete_ids"] == [athlete["id"]]
    assert len(client.get("/api/v1/athletes").json()) == 2
    assert anon_client.get(f"{ACCOUNT}/athletes/{athlete['id']}", headers=ana).status_code == 404


def test_caso_2_y_3_sin_parecidos_o_con_otra_fecha_u_otro_nombre_la_lista_es_vacia(anon_client, ana, club, athlete):
    for person in [
        {"name": "Nadie Parecido"},
        {"name": "Juan Perez", "birth_date": "2012-05-02"},
        {"name": "Juan Gomez", "birth_date": "2012-05-01"},
    ]:
        other = create_my_athlete(anon_client, ana, club, ci=None, **person)
        assert other["similar_athlete_ids"] == [], person


def test_caso_4_con_un_solo_ci_se_avisa_y_con_dos_ci_distintos_no(anon_client, ana, club, athlete):
    one_side_without_ci = create_my_athlete(anon_client, ana, club, name="Juan Perez", ci=None)
    both_with_ci = create_my_athlete(anon_client, ana, club, name="Juan Perez", ci="7777777")

    assert one_side_without_ci["similar_athlete_ids"] == [athlete["id"]]
    assert both_with_ci["similar_athlete_ids"] == [one_side_without_ci["id"]]  # el del CI distinto no cuenta


def test_caso_5_el_patch_que_cambia_el_nombre_o_la_fecha_tambien_avisa_sin_contarse_a_si_mismo(anon_client, ana, club, athlete):
    mine = create_my_athlete(anon_client, ana, club, name="Otra Persona", ci=None, birth_date="2011-01-01")
    url = f"{ACCOUNT}/athletes/{mine['id']}"

    by_name = anon_client.patch(url, headers=ana, json={"name": "juan perez", "birth_date": "2012-05-01"})
    untouched = anon_client.patch(url, headers=ana, json={"weight_kg": 41})

    assert by_name.json()["similar_athlete_ids"] == [athlete["id"]]
    assert untouched.json()["similar_athlete_ids"] == [athlete["id"]]
    assert mine["id"] not in by_name.json()["similar_athlete_ids"]


def test_caso_1_el_admin_tambien_recibe_los_parecidos_al_crear_y_al_editar(client, club, athlete):
    twin = client.post(
        "/api/v1/athletes",
        json={"name": "juan  PÉREZ", "birth_date": "2012-05-01", "gender": "male", "grade": "kup_6", "weight_kg": 40, "club_id": club["id"]},
    )
    other = client.post(
        "/api/v1/athletes",
        json={"name": "Otra", "birth_date": "2010-01-01", "gender": "male", "grade": "kup_6", "weight_kg": 40, "club_id": club["id"]},
    )

    assert (twin.status_code, twin.json()["similar_athlete_ids"]) == (201, [athlete["id"]])
    assert other.json()["similar_athlete_ids"] == []
    edited = client.patch(f"/api/v1/athletes/{other.json()['id']}", json={"name": "Juan Perez", "birth_date": "2012-05-01"})
    assert edited.json()["similar_athlete_ids"] == [athlete["id"], twin.json()["id"]]
    assert "similar_athlete_ids" not in client.get(f"/api/v1/athletes/{athlete['id']}").json()
