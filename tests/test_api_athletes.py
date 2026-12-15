import json

import pytest
from sqlalchemy import delete

from app.models import Category, Gender


def test_create_athlete_requires_existing_club(client):
    resp = client.post(
        "/api/v1/athletes",
        json={
            "name": "Sin Club",
            "ci": "5555555",
            "birth_date": "2010-01-01",
            "gender": "female",
            "grade": "kup_8",
            "weight_kg": 35,
            "club_id": 999,
        },
    )
    assert resp.status_code == 404


def test_create_and_get_athlete(client, athlete):
    assert athlete["name"] == "Juan Perez"
    assert athlete["club"]["name"] == "Dojang Central"

    resp = client.get(f"/api/v1/athletes/{athlete['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == athlete["id"]


def _athlete_payload(club, **overrides):
    payload = {
        "name": "Ana Rojas",
        "ci": "7654321",
        "birth_date": "2011-02-03",
        "gender": "female",
        "grade": "kup_4",
        "weight_kg": 36,
        "club_id": club["id"],
    }
    return {**payload, **overrides}


def test_ci_is_optional_and_several_athletes_can_have_none(client, club):
    without_field = _athlete_payload(club)
    del without_field["ci"]

    first = client.post("/api/v1/athletes", json=without_field)
    second = client.post("/api/v1/athletes", json=_athlete_payload(club, name="Otro", ci=None))

    assert first.status_code == second.status_code == 201
    assert first.json()["ci"] is None
    assert second.json()["ci"] is None


@pytest.mark.parametrize("ci", ["1234567", "12345", "123456789", "1234567-1A", "1234567-AB", "1234567-11"])
def test_valid_ci_is_accepted(client, club, ci):
    resp = client.post("/api/v1/athletes", json=_athlete_payload(club, ci=ci))

    assert resp.status_code == 201
    assert resp.json()["ci"] == ci


@pytest.mark.parametrize(
    "ci",
    ["1234", "1234567890", "ABC1234", "1234567-", "1234567-1", "1234567-1AB", "1234567 1A", "1234567-1a-", "١٢٣٤٥٦٧", "12.345.678"],
)
def test_invalid_ci_is_rejected(client, club, ci):
    resp = client.post("/api/v1/athletes", json=_athlete_payload(club, ci=ci))

    assert resp.status_code == 422


def test_weight_with_more_than_one_decimal_is_rejected(client, club, athlete):
    created = client.post("/api/v1/athletes", json=_athlete_payload(club, weight_kg=48.05))
    updated = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 48.05})

    assert created.status_code == updated.status_code == 422
    assert "un decimal como máximo" in created.json()["detail"][0]["msg"]
    assert client.post("/api/v1/athletes", json=_athlete_payload(club, weight_kg=48.1)).status_code == 201


def test_infinite_weight_is_rejected(client, club):
    # json.dumps writes the non-standard `Infinity` token, which the API's JSON parser accepts.
    body = json.dumps(_athlete_payload(club, weight_kg=float("inf")))
    resp = client.post("/api/v1/athletes", content=body, headers={"Content-Type": "application/json"})

    assert resp.status_code == 422


@pytest.mark.parametrize("empty", ["", "   "])
def test_empty_ci_is_stored_as_no_ci(client, club, empty):
    first = client.post("/api/v1/athletes", json=_athlete_payload(club, ci=empty))
    second = client.post("/api/v1/athletes", json=_athlete_payload(club, name="Otro", ci=empty))

    assert first.status_code == second.status_code == 201
    assert first.json()["ci"] is None
    assert second.json()["ci"] is None


def test_ci_is_trimmed_and_uppercased(client, club):
    resp = client.post("/api/v1/athletes", json=_athlete_payload(club, ci="  1234567-1a "))

    assert resp.status_code == 201
    assert resp.json()["ci"] == "1234567-1A"


def test_duplicate_ci_is_rejected_even_with_different_case_or_spaces(client, club):
    client.post("/api/v1/athletes", json=_athlete_payload(club, ci="1234567-1A"))

    resp = client.post("/api/v1/athletes", json=_athlete_payload(club, name="Otra", ci=" 1234567-1a"))

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Ya existe un atleta con ese CI"


def test_same_number_with_a_different_complement_is_another_person(client, club):
    first = client.post("/api/v1/athletes", json=_athlete_payload(club, ci="1234567"))
    second = client.post("/api/v1/athletes", json=_athlete_payload(club, name="Otra", ci="1234567-1A"))

    assert first.status_code == 201
    assert second.status_code == 201


def _registrations(client, category):
    return client.get("/api/v1/registrations", params={"category_id": category["id"]}).json()


def test_update_changes_only_the_sent_fields(client, athlete):
    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"name": "Juan Pérez Mamani"})

    assert resp.status_code == 200
    assert resp.json() == {**athlete, "name": "Juan Pérez Mamani"}


def test_update_ignores_null_in_fields_other_than_ci(client, athlete):
    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"name": None, "weight_kg": None})

    assert resp.status_code == 200
    assert resp.json() == athlete


def test_update_sets_normalizes_and_clears_the_ci(client, athlete):
    url = f"/api/v1/athletes/{athlete['id']}"

    assert client.patch(url, json={"ci": " 7654321-1a "}).json()["ci"] == "7654321-1A"
    assert client.patch(url, json={"ci": None}).json()["ci"] is None
    assert client.patch(url, json={"ci": "7654321"}).json()["ci"] == "7654321"
    assert client.patch(url, json={"ci": ""}).json()["ci"] is None


def test_update_rejects_an_invalid_ci(client, athlete):
    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"ci": "12AB"})

    assert resp.status_code == 422


def test_update_rejects_the_ci_of_another_athlete_but_accepts_its_own(client, club, athlete):
    other = client.post("/api/v1/athletes", json=_athlete_payload(club, ci="7654321")).json()

    own = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"ci": athlete["ci"]})
    taken = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"ci": other["ci"]})

    assert own.status_code == 200
    assert taken.status_code == 409
    assert taken.json()["detail"] == "Ya existe un atleta con ese CI"


def test_update_moves_the_athlete_to_another_club(client, athlete):
    other_club = client.post("/api/v1/clubs", json={"name": "Dojang Norte"}).json()

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"club_id": other_club["id"]})

    assert resp.status_code == 200
    assert resp.json()["club"]["name"] == "Dojang Norte"


def test_update_requires_existing_athlete_and_club(client, athlete):
    assert client.patch("/api/v1/athletes/999", json={"name": "X"}).status_code == 404
    assert client.patch(f"/api/v1/athletes/{athlete['id']}", json={"club_id": 999}).status_code == 404


def test_update_keeps_the_registration_when_the_athlete_still_fits(client, athlete, category):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 41})

    assert resp.status_code == 200
    assert len(_registrations(client, category)) == 1


@pytest.mark.parametrize("change", [{"weight_kg": 50}, {"gender": "female"}])
def test_update_that_no_longer_fits_needs_confirmation_and_changes_nothing(client, athlete, category, change):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json=change)

    assert resp.status_code == 409
    assert "Este cambio retira al atleta de: Principiantes · Cadete · Masculino · 37.1–41 kg (Copa Nacional)" in resp.json()["detail"]
    assert client.get(f"/api/v1/athletes/{athlete['id']}").json() == _as_read(athlete)
    assert len(_registrations(client, category)) == 1


@pytest.mark.parametrize("change", [{"weight_kg": 50}, {"gender": "female"}])
def test_confirmed_update_moves_the_registration_to_the_category_where_it_now_fits(
    client, athlete, category, change
):
    registration = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]}).json()

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json=change)

    assert resp.status_code == 200
    body = resp.json()
    assert {k: body[k] for k in _as_read(athlete)} == {**_as_read(athlete), **change}
    assert _registrations(client, category) == []
    moved = client.get("/api/v1/registrations").json()
    assert [(r["id"], r["weigh_in_status"]) for r in moved] == [(registration["id"], "pending")]
    assert body["moved_registrations"] == [{"registration_id": registration["id"], "category_id": moved[0]["category"]["id"]}]
    assert body["withdrawn_category_ids"] == []


def test_confirmed_update_withdraws_the_athlete_when_it_fits_no_category_of_the_tournament(client, athlete, category):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})

    resp = client.patch(
        f"/api/v1/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"birth_date": "2040-01-01"}
    )

    assert resp.status_code == 200
    assert (resp.json()["moved_registrations"], resp.json()["withdrawn_category_ids"]) == ([], [category["id"]])
    assert client.get("/api/v1/registrations").json() == []


@pytest.mark.parametrize("change", [{"weight_kg": 50}, {"gender": "female"}])
@pytest.mark.parametrize("status", ["in_progress"])  # en weigh_in el admin confirma el retiro (test_api_admin_corrects.py)
def test_update_that_no_longer_fits_is_rejected_once_registration_closed(
    client, athlete, category, tournament, set_tournament_status, change, status
):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], status)
    url = f"/api/v1/athletes/{athlete['id']}"

    resp = client.patch(url, params={"confirm_withdrawal": True}, json=change)

    assert resp.status_code == 409
    assert "torneo «Copa Nacional»" in resp.json()["detail"]
    assert client.get(url).json() == _as_read(athlete)
    assert len(_registrations(client, category)) == 1


def test_grade_change_out_of_the_category_needs_confirmation_in_registration_open(client, athlete, category):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    url = f"/api/v1/athletes/{athlete['id']}"

    resp = client.patch(url, json={"grade": "kup_5"})

    assert resp.status_code == 409
    assert client.get(url).json() == _as_read(athlete)
    resp = client.patch(url, params={"confirm_withdrawal": True}, json={"grade": "kup_5"})
    assert resp.status_code == 200
    assert _registrations(client, category) == []


def test_birth_date_change_out_of_the_category_is_rejected_while_the_tournament_is_in_progress(
    client, athlete, category, tournament, set_tournament_status
):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "in_progress")

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"birth_date": "2010-01-01"})

    assert resp.status_code == 409
    assert "torneo «Copa Nacional»" in resp.json()["detail"]
    assert len(_registrations(client, category)) == 1


@pytest.mark.parametrize("change", [{"grade": "kup_7"}, {"birth_date": "2012-12-31"}])
def test_grade_or_birth_date_change_that_still_fits_keeps_the_registration(client, athlete, category, change):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json=change)

    assert resp.status_code == 200
    assert len(_registrations(client, category)) == 1


def test_update_that_still_fits_is_allowed_while_the_tournament_is_in_progress(
    client, athlete, category, tournament, set_tournament_status
):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "in_progress")

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 41})

    assert resp.status_code == 200
    assert resp.json() == {**athlete, "weight_kg": 41}
    assert len(_registrations(client, category)) == 1


def test_other_fields_can_still_be_edited_while_the_tournament_is_in_progress(
    client, athlete, category, tournament, set_tournament_status
):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "in_progress")

    resp = client.patch(
        f"/api/v1/athletes/{athlete['id']}",
        json={"name": "Juan P.", "grade": "kup_7", "weight_kg": athlete["weight_kg"], "gender": "male"},
    )

    assert resp.status_code == 200
    assert resp.json()["grade"] == "kup_7"


def test_update_is_allowed_after_the_tournament_finished_and_keeps_the_registration(
    client, athlete, category, tournament, set_tournament_status
):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "finished")

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 50})

    assert resp.status_code == 200
    assert len(_registrations(client, category)) == 1


def test_only_tournaments_with_open_registration_withdraw_the_athlete(
    client, athlete, category, tournament, set_tournament_status, find_category
):
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    set_tournament_status(client, tournament["id"], "finished")
    next_tournament = client.post(
        "/api/v1/tournaments", json={"name": "Copa Siguiente", "date": "2027-03-01", "location": "La Paz"}
    ).json()
    set_tournament_status(client, next_tournament["id"], "registration_open")
    next_category = find_category(next_tournament["id"], "male", "Junior", "Hasta 48 kg")
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": next_category["id"]})

    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"weight_kg": 50})

    assert resp.status_code == 200
    assert len(_registrations(client, category)) == 1
    assert _registrations(client, next_category) == []


@pytest.fixture()
def searchable_athletes(client, club):
    people = [
        ("Ana Pérez", "1234567"),
        ("Luis Núñez", "7654321-1A"),
        ("María Quispe", None),
    ]
    for name, ci in people:
        client.post("/api/v1/athletes", json=_athlete_payload(club, name=name, ci=ci))


def _search(client, q):
    resp = client.get("/api/v1/athletes", params={"q": q})
    assert resp.status_code == 200
    return [athlete["name"] for athlete in resp.json()]


def test_list_without_q_returns_everyone_ordered_by_name(client, searchable_athletes):
    assert [a["name"] for a in client.get("/api/v1/athletes").json()] == ["Ana Pérez", "Luis Núñez", "María Quispe"]


@pytest.mark.parametrize("q", ["", "   "])
def test_blank_q_does_not_filter(client, searchable_athletes, q):
    assert len(_search(client, q)) == 3


@pytest.mark.parametrize("q", ["perez", "PÉREZ", "pérez", "  ana  ", "a pe"])
def test_search_by_name_ignores_case_and_accents(client, searchable_athletes, q):
    assert _search(client, q) == ["Ana Pérez"]


def test_search_accents_in_the_query_match_unaccented_text_and_vice_versa(client, searchable_athletes):
    assert _search(client, "nunez") == ["Luis Núñez"]
    assert _search(client, "núñez") == ["Luis Núñez"]


@pytest.mark.parametrize("q", ["1234567", "2345", "7654321-1a", "-1A"])
def test_search_by_ci_matches_part_of_the_number(client, searchable_athletes, q):
    assert len(_search(client, q)) == 1


def test_search_without_matches_returns_an_empty_list(client, searchable_athletes):
    assert _search(client, "zzz") == []


def test_athletes_without_ci_are_found_by_name_but_never_by_none(client, searchable_athletes):
    assert _search(client, "quispe") == ["María Quispe"]
    assert _search(client, "none") == []


def test_grade_is_required_to_create_an_athlete(client, club):
    payload = _athlete_payload(club)
    del payload["grade"]

    resp = client.post("/api/v1/athletes", json=payload)

    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["body", "grade"]


def test_grade_only_accepts_the_fixed_values(client, club):
    resp = client.post("/api/v1/athletes", json=_athlete_payload(club, grade="verde"))

    assert resp.status_code == 422



def test_grade_can_be_edited(client, athlete):
    resp = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"grade": "dan"})

    assert resp.status_code == 200
    assert resp.json()["grade"] == "dan"



def test_height_is_optional_and_stored(client, club):
    without = client.post("/api/v1/athletes", json=_athlete_payload(club, ci=None))
    with_height = client.post("/api/v1/athletes", json=_athlete_payload(club, height_cm=152))

    assert without.status_code == 201
    assert without.json()["height_cm"] is None
    assert with_height.status_code == 201
    assert with_height.json()["height_cm"] == 152


def test_update_changes_and_clears_the_height(client, athlete):
    url = f"/api/v1/athletes/{athlete['id']}"

    assert client.patch(url, json={"height_cm": 160}).json()["height_cm"] == 160
    assert client.patch(url, json={"name": "Otro Nombre"}).json()["height_cm"] == 160
    assert client.patch(url, json={"height_cm": None}).json()["height_cm"] is None


@pytest.mark.parametrize("height", [49, 251, 150.5])
def test_invalid_height_is_rejected(client, club, athlete, height):
    created = client.post("/api/v1/athletes", json=_athlete_payload(club, height_cm=height))
    updated = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"height_cm": height})

    assert created.status_code == 422
    assert updated.status_code == 422


def _eligible_categories(client, athlete, tournament):
    return client.get(f"/api/v1/athletes/{athlete['id']}/eligible-categories", params={"tournament_id": tournament["id"]})


def test_eligible_categories_with_default_structure_is_exactly_one(client, athlete, tournament, category):
    resp = _eligible_categories(client, athlete, tournament)

    assert resp.status_code == 200
    assert [(c["discipline"], c["id"]) for c in resp.json() if c["discipline"] == "sparring"] == [("sparring", category["id"])]
    assert [c["discipline"] for c in resp.json()].count("poomsae") == 1


def test_eligible_categories_empty_when_athlete_fits_none(client, club, tournament, db_session):
    ana = client.post("/api/v1/athletes", json=_athlete_payload(club)).json()
    db_session.execute(delete(Category).where(Category.gender == Gender.FEMALE))
    db_session.commit()

    assert _eligible_categories(client, ana, tournament).json() == []


def test_eligible_categories_only_from_the_requested_tournament(client, athlete, tournament, category):
    other = client.post("/api/v1/tournaments", json={"name": "Otra Copa", "date": "2026-12-01", "location": "Sucre"}).json()

    resp = _eligible_categories(client, athlete, other)

    assert resp.status_code == 200
    assert category["id"] not in [c["id"] for c in resp.json()]
    assert all(c["tournament_id"] == other["id"] for c in resp.json())



def test_eligible_categories_athlete_not_found(client, tournament):
    resp = client.get("/api/v1/athletes/9999/eligible-categories", params={"tournament_id": tournament["id"]})

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Atleta no encontrado"


def test_eligible_categories_tournament_not_found(client, athlete):
    resp = client.get(f"/api/v1/athletes/{athlete['id']}/eligible-categories", params={"tournament_id": 9999})

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Torneo no encontrado"


def test_eligible_categories_requires_tournament_id(client, athlete):
    assert client.get(f"/api/v1/athletes/{athlete['id']}/eligible-categories").status_code == 422


def test_eligible_categories_requires_token(anon_client, athlete, tournament):
    assert _eligible_categories(anon_client, athlete, tournament).status_code == 401


def _as_read(created):
    """Lo que devuelve un `GET`: lo mismo que el `POST` o el `PATCH`, sin el aviso de parecidos."""
    return {key: value for key, value in created.items() if key not in ("similar_athlete_ids", "moved_registrations", "withdrawn_category_ids")}
