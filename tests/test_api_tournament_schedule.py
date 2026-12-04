"""Lo del torneo para el día del evento que trae el esqueleto de la 0.11.0: áreas por defecto y campos de la hora estimada."""

import pytest
from sqlalchemy import select

from app.models import Area


def test_a_new_tournament_starts_with_two_areas(draft_tournament, db_session):
    areas = db_session.scalars(select(Area).where(Area.tournament_id == draft_tournament["id"]).order_by(Area.id)).all()

    assert [(area.name, area.color) for area in areas] == [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]


def test_a_new_tournament_has_no_matches_start_and_ten_minute_matches(draft_tournament):
    assert draft_tournament["matches_start_at"] is None
    assert draft_tournament["match_duration_minutes"] == 10


def test_the_matches_start_is_stored_in_utc_and_can_be_cleared(client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"

    set_resp = client.patch(url, json={"matches_start_at": "2026-11-15T09:00:00-04:00"})
    cleared = client.patch(url, json={"matches_start_at": None})

    assert set_resp.status_code == 200
    assert set_resp.json()["matches_start_at"] == "2026-11-15T13:00:00Z"
    assert cleared.json()["matches_start_at"] is None


def test_the_matches_start_needs_a_time_zone(client, draft_tournament):
    resp = client.patch(f"/api/v1/tournaments/{draft_tournament['id']}", json={"matches_start_at": "2026-11-15T09:00:00"})

    assert resp.status_code == 422


@pytest.mark.parametrize("status, status_code", [("weigh_in", 200), ("in_progress", 409), ("finished", 409)])
def test_the_matches_start_changes_only_until_the_tournament_starts(
    client, draft_tournament, set_tournament_status, status, status_code
):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    set_tournament_status(client, draft_tournament["id"], status)

    resp = client.patch(url, json={"matches_start_at": "2026-11-15T09:00:00-04:00"})

    assert resp.status_code == status_code


def test_the_match_duration_changes_in_draft(client, draft_tournament):
    resp = client.patch(f"/api/v1/tournaments/{draft_tournament['id']}", json={"match_duration_minutes": 12})

    assert resp.status_code == 200
    assert resp.json()["match_duration_minutes"] == 12


@pytest.mark.parametrize("minutes", [0, 61, None])
def test_the_match_duration_rejects_out_of_range_or_empty(client, draft_tournament, minutes):
    resp = client.patch(f"/api/v1/tournaments/{draft_tournament['id']}", json={"match_duration_minutes": minutes})

    assert resp.status_code == 422


def test_the_match_duration_does_not_change_after_draft(client, tournament):
    resp = client.patch(f"/api/v1/tournaments/{tournament['id']}", json={"match_duration_minutes": 12})

    assert resp.status_code == 409
