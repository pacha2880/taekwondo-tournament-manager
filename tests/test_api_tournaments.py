from datetime import datetime, timedelta, timezone

import pytest

from app import clock as app_clock
from app.models import current_status
from app.models import Tournament, TournamentStatus

DEADLINE = datetime(2027, 6, 1, 12, 0)  # UTC sin zona, como se guarda


def _parse_utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))  # Python 3.10 no entiende la Z


def _future_deadline(days=30):
    return (app_clock.utc_now() + timedelta(days=days)).isoformat()


def test_a_draft_tournament_is_patched_field_by_field_but_never_its_status(client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    assert draft_tournament["status"] == "draft"
    assert draft_tournament["registration_deadline"] is None

    renamed = client.patch(url, json={"name": "Copa Corregida"})
    with_status = client.patch(url, json={"status": "finished"})
    emptied = client.patch(url, json={"date": None, "name": None})

    assert renamed.json()["name"] == "Copa Corregida"
    assert with_status.status_code == 422
    assert emptied.status_code == 422
    assert emptied.json()["detail"] == "Estos campos no pueden quedar vacíos: name, date"
    assert client.get(url).json()["status"] == "draft"


def test_missing_tournament_is_404_for_reads_and_actions(client):
    assert client.get("/api/v1/tournaments/999").status_code == 404
    for action in ("start", "finish", "open-registration", "close-registration"):
        assert client.post(f"/api/v1/tournaments/999/{action}").status_code == 404, action


def test_the_deadline_in_draft_is_future_with_zone_before_the_day_in_utc_and_can_be_cleared(client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    deadline = app_clock.utc_now().replace(microsecond=0) + timedelta(days=30)
    bolivia = timezone(timedelta(hours=-4))
    past = (app_clock.utc_now() - timedelta(minutes=1)).isoformat()
    naive = (app_clock.utc_now() + timedelta(days=30)).replace(tzinfo=None).isoformat()

    resp = client.patch(url, json={"registration_deadline": deadline.astimezone(bolivia).isoformat()})
    assert resp.status_code == 200
    assert _parse_utc(resp.json()["registration_deadline"]) == deadline
    assert resp.json()["registration_deadline"].endswith(("Z", "+00:00"))
    assert client.get(url).json()["registration_deadline"] == resp.json()["registration_deadline"]

    in_the_past = client.patch(url, json={"registration_deadline": past})
    assert in_the_past.status_code == 422
    assert in_the_past.json()["detail"] == "La fecha límite de inscripción debe ser futura"
    assert client.patch(url, json={"registration_deadline": naive}).status_code == 422

    # El día del torneo (2026-11-15) se cuenta en UTC: las 21:00 en Bolivia ya son el 15 en UTC.
    for deadline_text, status_code in [
        ("2026-11-15T00:00:00+00:00", 422),
        ("2026-11-14T21:00:00-04:00", 422),
        ("2026-11-14T23:59:00+00:00", 200),
    ]:
        resp = client.patch(url, json={"registration_deadline": deadline_text})
        assert resp.status_code == status_code, deadline_text
        if status_code == 422:
            assert resp.json()["detail"] == "La fecha límite de inscripción debe ser anterior al día del torneo (en UTC)"

    cleared = client.patch(url, json={"registration_deadline": None})
    assert cleared.status_code == 200
    assert cleared.json()["registration_deadline"] is None


def test_from_draft_only_open_registration_works_and_needs_a_future_deadline(client, draft_tournament, clock):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"

    without_deadline = client.post(f"{url}/open-registration")
    close = client.post(f"{url}/close-registration")
    finish = client.post(f"{url}/finish")
    client.patch(url, json={"registration_deadline": _future_deadline(1)})
    clock.advance(days=2)
    expired = client.post(f"{url}/open-registration")
    client.patch(url, json={"registration_deadline": _future_deadline()})
    opened = client.post(f"{url}/open-registration")

    assert without_deadline.status_code == 409
    assert close.status_code == 409
    assert finish.status_code == 409
    assert finish.json()["detail"] == "Solo se puede finalizar un torneo en curso"
    assert expired.status_code == 409
    assert opened.status_code == 200
    assert opened.json()["status"] == "registration_open"


def test_tournament_goes_through_the_whole_cycle_and_each_action_only_works_from_its_own_status(client, tournament):
    url = f"/api/v1/tournaments/{tournament['id']}"
    assert tournament["status"] == "registration_open"

    reopen = client.post(f"{url}/open-registration")
    early_start = client.post(f"{url}/start")
    closed = client.post(f"{url}/close-registration")
    close_again = client.post(f"{url}/close-registration")
    reopen_in_weigh_in = client.post(f"{url}/open-registration")
    started = client.post(f"{url}/start")
    start_again = client.post(f"{url}/start")
    reopen_in_progress = client.post(f"{url}/open-registration")
    finished = client.post(f"{url}/finish")
    finish_again = client.post(f"{url}/finish")
    reopen_finished = client.post(f"{url}/open-registration")

    assert closed.status_code == 200
    assert closed.json()["status"] == "weigh_in"
    assert abs(app_clock.utc_now() - _parse_utc(closed.json()["registration_deadline"])) < timedelta(seconds=5)
    assert started.json()["status"] == "in_progress"
    assert finished.json()["status"] == "finished"
    assert early_start.status_code == 409
    assert early_start.json()["detail"] == "El torneo solo se inicia desde el pesaje"
    assert start_again.status_code == 409
    assert start_again.json()["detail"] == "El torneo ya empezó"
    for rejected in (reopen, close_again, reopen_in_weigh_in, reopen_in_progress, finish_again, reopen_finished):
        assert rejected.status_code == 409


def _festival_category(client, tournament):
    categories = client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json()
    return next(c for c in categories if c["age_label"] == "Festival" and c["gender"] == "male")


def _register_children(client, club, festival, n):
    for i in range(n):
        athlete = client.post(
            "/api/v1/athletes",
            json={
                "name": f"Niño {i}", "ci": str(8000000 + i), "birth_date": "2018-03-01", "gender": "male",
                "grade": "kup_10", "weight_kg": 20, "club_id": club["id"],
            },
        ).json()
        resp = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": festival["id"]})
        assert resp.status_code == 201


def test_start_draws_categories_with_two_or_more_and_finish_waits_for_their_matches_but_not_byes_or_festival(
    client, club, category, tournament, register_n_athletes, find_category, score_rounds, set_tournament_status
):
    url = f"/api/v1/tournaments/{tournament['id']}"
    lone = find_category(tournament["id"], "male", "Cadete", "41.1–45 kg")
    empty = find_category(tournament["id"], "male", "Cadete", "45.1–49 kg")
    festival = _festival_category(client, tournament)
    register_n_athletes(client, club, category, 3)
    solo = client.post(
        "/api/v1/athletes",
        json={"name": "Solo", "ci": "9000000", "birth_date": "2012-01-01", "gender": "male", "grade": "kup_6",
              "weight_kg": 43, "club_id": club["id"]},
    ).json()
    client.post("/api/v1/registrations", json={"athlete_id": solo["id"], "category_id": lone["id"]})
    _register_children(client, club, festival, 2)

    set_tournament_status(client, tournament["id"], "in_progress")

    listed = client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json()
    with_bracket = {c["id"] for c in listed if c["has_bracket"]}
    assert with_bracket == {category["id"]}
    assert {lone["id"], empty["id"], festival["id"]}.isdisjoint(with_bracket)
    assert client.get(f"/api/v1/categories/{festival['id']}/bracket").status_code == 404

    matches = client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]
    [bye] = [m for m in matches if m["status"] == "bye"]
    [semifinal] = [m for m in matches if m["round_number"] == 1 and m["status"] == "pending"]
    [final] = [m for m in matches if m["next_match_id"] is None]
    before = client.post(f"{url}/finish")
    score_rounds(client, semifinal["id"], (10, 5), (10, 5))
    score_rounds(client, final["id"], (10, 5), (10, 5))

    assert before.status_code == 409
    assert before.json()["detail"] == "Quedan combates por jugar en: Principiantes · Cadete · Masculino · 37.1–41 kg"
    assert client.get(f"/api/v1/matches/{bye['id']}").json()["status"] == "bye"
    assert client.post(f"{url}/finish").status_code == 200


def test_start_draws_with_the_disqualified_already_marked(
    client, club, category, tournament, register_n_athletes, set_tournament_status
):
    register_n_athletes(client, club, category, 2)
    set_tournament_status(client, tournament["id"], "in_progress", weigh_everyone=False)

    [match] = client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]

    assert match["status"] == "no_contest"  # los dos quedaron en no_show al iniciar


def test_current_status_turns_into_weigh_in_only_once_the_deadline_passes():
    cases = [
        (TournamentStatus.REGISTRATION_OPEN, DEADLINE, DEADLINE - timedelta(seconds=1), TournamentStatus.REGISTRATION_OPEN),
        (TournamentStatus.REGISTRATION_OPEN, DEADLINE, DEADLINE, TournamentStatus.WEIGH_IN),
        (TournamentStatus.REGISTRATION_OPEN, DEADLINE, DEADLINE + timedelta(days=1), TournamentStatus.WEIGH_IN),
        (TournamentStatus.DRAFT, DEADLINE, DEADLINE + timedelta(days=1), TournamentStatus.DRAFT),
        (TournamentStatus.IN_PROGRESS, DEADLINE, DEADLINE + timedelta(days=1), TournamentStatus.IN_PROGRESS),
        (TournamentStatus.REGISTRATION_OPEN, None, DEADLINE, TournamentStatus.REGISTRATION_OPEN),
    ]
    for stored_status, deadline, now, expected in cases:
        assert current_status(stored_status, deadline, now.replace(tzinfo=timezone.utc)) == expected, (stored_status, now)


def test_while_registration_is_open_the_date_and_deadline_are_checked_together(client, tournament):
    url = f"/api/v1/tournaments/{tournament['id']}"

    onto_deadline = client.patch(url, json={"date": "2026-11-01"})
    assert onto_deadline.status_code == 422
    assert client.get(url).json()["date"] == "2026-11-15"

    moved = client.patch(url, json={"registration_deadline": _future_deadline(60)})
    cleared = client.patch(url, json={"registration_deadline": None})
    assert moved.status_code == 200
    assert cleared.status_code == 422
    assert client.get(url).json()["registration_deadline"] == moved.json()["registration_deadline"]

    # Sin inscritos la fecha puede pasar a otro año, y en el mismo PATCH se valida contra la fecha límite nueva.
    both = client.patch(url, json={"date": "2027-01-10", "registration_deadline": "2027-01-09T12:00:00+00:00"})
    assert both.status_code == 200


@pytest.mark.parametrize("status", ["registration_open", "finished"])
def test_with_registrations_the_date_cannot_move_to_another_year(
    client, club, category, tournament, register_n_athletes, set_tournament_status, status
):
    # Hallazgo del modo caos: la edad se cuenta por el año del torneo, así que otro año dejaba a los inscritos fuera
    # de su división de edad sin que nadie lo revisara.
    register_n_athletes(client, club, category, 1)  # uno solo: sin llave, `finish` no espera combates
    set_tournament_status(client, tournament["id"], status)
    url = f"/api/v1/tournaments/{tournament['id']}"

    other_year = client.patch(url, json={"date": "2027-01-10"})
    same_year = client.patch(url, json={"date": "2026-12-20"})

    assert other_year.status_code == 409
    assert "año" in other_year.json()["detail"]
    assert same_year.status_code == 200
    assert client.get(url).json()["date"] == "2026-12-20"


@pytest.mark.parametrize("status", ["weigh_in", "finished"])
def test_after_registration_closed_only_the_deadline_is_locked(client, tournament, set_tournament_status, status):
    set_tournament_status(client, tournament["id"], status)
    url = f"/api/v1/tournaments/{tournament['id']}"

    deadline = client.patch(url, json={"registration_deadline": _future_deadline()})
    location = client.patch(url, json={"location": "Sucre"})
    postponed = client.patch(url, json={"date": "2025-10-01"})  # antes de la fecha límite: ya es historia

    assert deadline.status_code == 409
    assert location.status_code == 200
    assert location.json()["location"] == "Sucre"
    assert postponed.status_code == 200


def test_the_tournament_enters_weigh_in_when_the_deadline_passes_without_writing_it(
    client, tournament, clock, db_session
):
    url = f"/api/v1/tournaments/{tournament['id']}"
    clock.advance(days=366)

    assert client.get(url).json()["status"] == "weigh_in"
    assert client.post(f"{url}/close-registration").status_code == 409
    assert client.patch(url, json={"registration_deadline": _future_deadline()}).status_code == 409
    assert db_session.get(Tournament, tournament["id"]).stored_status == TournamentStatus.REGISTRATION_OPEN
    assert client.post(f"{url}/start").status_code == 200
