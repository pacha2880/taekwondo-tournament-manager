"""Casos de las tablas de la 0.11.0 (docs/BACKLOG.md) que ya cubre el esqueleto. El número es la fila de su tabla."""

import pytest
from sqlalchemy import select

from app.models import Area


# Tabla «Áreas y su borrado»


def test_caso_1_un_torneo_nuevo_nace_con_dos_areas(draft_tournament, db_session):
    areas = db_session.scalars(select(Area).where(Area.tournament_id == draft_tournament["id"]).order_by(Area.id)).all()

    assert [(area.name, area.color) for area in areas] == [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]


# Tabla «Hora estimada»


def test_caso_1_un_torneo_nuevo_no_tiene_hora_de_inicio_y_dura_10_minutos(draft_tournament):
    assert draft_tournament["matches_start_at"] is None
    assert draft_tournament["match_duration_minutes"] == 10


def test_caso_2_la_hora_de_inicio_se_guarda_en_utc_y_se_borra_con_null(client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"

    set_resp = client.patch(url, json={"matches_start_at": "2026-11-15T09:00:00-04:00"})
    cleared = client.patch(url, json={"matches_start_at": None})

    assert set_resp.status_code == 200
    assert set_resp.json()["matches_start_at"] == "2026-11-15T13:00:00Z"
    assert cleared.json()["matches_start_at"] is None


def test_caso_2_la_hora_de_inicio_exige_zona_horaria(client, draft_tournament):
    resp = client.patch(f"/api/v1/tournaments/{draft_tournament['id']}", json={"matches_start_at": "2026-11-15T09:00:00"})

    assert resp.status_code == 422


@pytest.mark.parametrize("status, status_code", [("weigh_in", 200), ("in_progress", 409), ("finished", 409)])
def test_caso_2_la_hora_de_inicio_se_cambia_solo_hasta_iniciar(
    client, draft_tournament, set_tournament_status, status, status_code
):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    set_tournament_status(client, draft_tournament["id"], status)

    resp = client.patch(url, json={"matches_start_at": "2026-11-15T09:00:00-04:00"})

    assert resp.status_code == status_code


def test_caso_3_la_duracion_se_cambia_en_draft(client, draft_tournament):
    resp = client.patch(f"/api/v1/tournaments/{draft_tournament['id']}", json={"match_duration_minutes": 12})

    assert resp.status_code == 200
    assert resp.json()["match_duration_minutes"] == 12


@pytest.mark.parametrize("minutes", [0, 61, None])
def test_caso_3_la_duracion_rechaza_fuera_de_rango_o_null(client, draft_tournament, minutes):
    resp = client.patch(f"/api/v1/tournaments/{draft_tournament['id']}", json={"match_duration_minutes": minutes})

    assert resp.status_code == 422


def test_caso_3_la_duracion_no_se_cambia_despues_de_draft(client, tournament):
    resp = client.patch(f"/api/v1/tournaments/{tournament['id']}", json={"match_duration_minutes": 12})

    assert resp.status_code == 409


# Tabla «Fases del combate e inspección»


def test_caso_13_un_combate_terminado_no_tiene_fase(client, club, category, register_n_athletes, generate_bracket):
    register_n_athletes(client, club, category, 5)

    matches = generate_bracket(client, category).json()["matches"]

    assert {m["phase"] for m in matches if m["status"] == "bye"} == {None}
    assert {m["phase"] for m in matches if m["status"] == "pending"} == {"pending"}

