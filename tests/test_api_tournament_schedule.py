from sqlalchemy import select

from app.models import Area, Tournament, TournamentStatus


def test_areas_caso_1_y_hora_estimada_casos_1_a_3_un_torneo_nuevo_y_sus_campos_en_draft(
    client, draft_tournament, db_session
):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    areas = db_session.scalars(select(Area).where(Area.tournament_id == draft_tournament["id"]).order_by(Area.id)).all()

    assert [(area.name, area.color) for area in areas] == [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]
    assert draft_tournament["matches_start_at"] is None
    assert draft_tournament["match_duration_minutes"] == 10

    set_resp = client.patch(url, json={"matches_start_at": "2026-11-15T09:00:00-04:00"})
    naive = client.patch(url, json={"matches_start_at": "2026-11-15T09:00:00"})
    cleared = client.patch(url, json={"matches_start_at": None})
    assert set_resp.status_code == 200
    assert set_resp.json()["matches_start_at"] == "2026-11-15T13:00:00Z"
    assert naive.status_code == 422
    assert cleared.json()["matches_start_at"] is None

    resp = client.patch(url, json={"match_duration_minutes": 12})
    assert resp.status_code == 200
    assert resp.json()["match_duration_minutes"] == 12
    for minutes in (0, 61, None):
        assert client.patch(url, json={"match_duration_minutes": minutes}).status_code == 422, minutes


def test_hora_estimada_casos_2_y_3_y_fases_caso_13_lo_que_se_cambia_en_cada_estado(
    client, club, category, db_session, register_n_athletes, set_tournament_status, generate_bracket
):
    tournament_id = category["tournament_id"]
    url = f"/api/v1/tournaments/{tournament_id}"
    start = {"matches_start_at": "2026-11-15T09:00:00-04:00"}
    register_n_athletes(client, club, category, 5)

    duration_outside_draft = client.patch(url, json={"match_duration_minutes": 12})
    assert duration_outside_draft.status_code == 409
    set_tournament_status(client, tournament_id, "weigh_in")
    start_time_before_starting = client.patch(url, json=start)
    assert start_time_before_starting.status_code == 200
    matches = generate_bracket(client, category).json()["matches"]
    assert client.patch(url, json=start).status_code == 409
    db_session.get(Tournament, tournament_id).stored_status = TournamentStatus.FINISHED
    db_session.commit()
    assert client.patch(url, json=start).status_code == 409

    assert {m["phase"] for m in matches if m["status"] == "bye"} == {None}
    assert {m["phase"] for m in matches if m["status"] == "pending"} == {"pending"}
