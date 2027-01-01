import json

import pytest
from sqlalchemy import delete

from app.services import athletes
from app.models import Athlete, Category, Gender

CI_TAKEN = "Ya existe un atleta con ese CI"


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


def _registrations(client, category):
    return client.get("/api/v1/registrations", params={"category_id": category["id"]}).json()


def _register(client, athlete, category):
    resp = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    assert resp.status_code == 201
    return resp.json()


def _as_get_without_write_only_warnings(created):
    return {key: value for key, value in created.items() if key not in ("similar_athlete_ids", "moved_registrations", "withdrawn_category_ids")}


def test_create_get_and_missing_references(client, club, athlete):
    assert athlete["name"] == "Juan Perez"
    assert athlete["club"]["name"] == "Dojang Central"
    resp = client.get(f"/api/v1/athletes/{athlete['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == athlete["id"]

    assert client.post("/api/v1/athletes", json=_athlete_payload(club, club_id=999)).status_code == 404
    assert client.patch("/api/v1/athletes/999", json={"name": "X"}).status_code == 404
    assert client.patch(f"/api/v1/athletes/{athlete['id']}", json={"club_id": 999}).status_code == 404


def test_ci_format_is_validated_on_create_and_update(client, club):
    for n, ci in enumerate(["1234567", "12345", "123456789", "1234567-1A", "1234567-AB", "1234567-11"]):
        resp = client.post("/api/v1/athletes", json=_athlete_payload(club, name=f"Valida {n}", ci=ci))
        assert (resp.status_code, resp.json().get("ci")) == (201, ci)

    invalid = ["1234", "1234567890", "ABC1234", "1234567-", "1234567-1", "1234567-1AB", "1234567 1A", "1234567-1a-", "١٢٣٤٥٦٧", "12.345.678"]
    accepted = [ci for ci in invalid if client.post("/api/v1/athletes", json=_athlete_payload(club, ci=ci)).status_code != 422]
    assert accepted == []
    assert client.patch(f"/api/v1/athletes/{resp.json()['id']}", json={"ci": "12AB"}).status_code == 422


NEEDS_CI_OR_DECLARATION = "Escribe el CI o marca que no tiene"
CI_MUST_BE_EMPTY = "Si no tiene CI, deja el CI vacío"
BLANK_CIS = [{"ci": None}, {"ci": ""}, {"ci": "   "}]
NOT_DECLARED = [{}, {"has_no_ci": False}, {"has_no_ci": None}]


def _ci_problem(message, sent):
    return {"type": "value_error", "loc": ["body", "ci"], "msg": message, "input": sent.get("ci"), "ctx": {"error": {}}}


def _payload_without_ci(club, **overrides):
    payload = _athlete_payload(club, **overrides)
    if "ci" not in overrides:
        del payload["ci"]
    return payload


def test_an_athlete_is_created_without_ci_only_when_it_is_declared(client, club):
    for n, blank in enumerate([{}, *BLANK_CIS]):
        declared = client.post("/api/v1/athletes", json=_payload_without_ci(club, name=f"Sin CI {n}", has_no_ci=True, **blank))
        assert (declared.status_code, declared.json()["ci"]) == (201, None), blank
        assert "has_no_ci" not in declared.json()
        for not_declared in NOT_DECLARED:
            refused = client.post("/api/v1/athletes", json=_payload_without_ci(club, **blank, **not_declared))
            assert (refused.status_code, refused.json()["detail"]) == (422, [_ci_problem(NEEDS_CI_OR_DECLARATION, blank)]), blank
    assert len(client.get("/api/v1/athletes").json()) == 4


def test_an_update_clears_the_ci_only_when_it_is_declared(client, athlete):
    url = f"/api/v1/athletes/{athlete['id']}"
    for blank in BLANK_CIS:
        for not_declared in NOT_DECLARED:
            refused = client.patch(url, json={**blank, **not_declared, "name": "Otro"})
            assert (refused.status_code, refused.json()["detail"]) == (422, [_ci_problem(NEEDS_CI_OR_DECLARATION, blank)]), blank
    assert client.get(url).json() == _as_get_without_write_only_warnings(athlete)
    for blank in [{}, *BLANK_CIS]:
        assert client.patch(url, json={"ci": "1234567"}).json()["ci"] == "1234567"
        assert client.patch(url, json={**blank, "has_no_ci": True}).json()["ci"] is None, blank
    for untouched in NOT_DECLARED:
        assert client.patch(url, json={"name": "Sin CI", **untouched}).status_code == 200


def test_a_ci_sent_with_the_declaration_is_refused(client, club, athlete):
    both = {"ci": " 7654321 ", "has_no_ci": True}
    created = client.post("/api/v1/athletes", json=_athlete_payload(club, **both))
    updated = client.patch(f"/api/v1/athletes/{athlete['id']}", json=both)

    assert created.status_code == updated.status_code == 422
    assert created.json()["detail"] == updated.json()["detail"] == [_ci_problem(CI_MUST_BE_EMPTY, both)]


def test_the_ci_refusal_goes_in_its_place_among_the_other_fields_and_after_their_own_format(client, club, athlete):
    def fields_refused(**sent):
        created = client.post("/api/v1/athletes", json=_payload_without_ci(club, **sent)).json()["detail"]
        updated = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"ci": None, **sent}).json()["detail"]
        assert [(e["type"], e["loc"][1]) for e in created] == [(e["type"], e["loc"][1]) for e in updated]
        return [(e["type"], e["loc"][1]) for e in created]

    assert fields_refused(name="", weight_kg=0) == [("string_too_short", "name"), ("value_error", "ci"), ("greater_than", "weight_kg")]
    assert fields_refused(has_no_ci="quizás") == [("bool_parsing", "has_no_ci")]
    assert fields_refused(ci="12", has_no_ci=True) == [("value_error", "ci")]
    assert fields_refused(ci=5, has_no_ci=7) == [("string_type", "ci"), ("bool_parsing", "has_no_ci")]


def test_ci_is_normalized(client, club, athlete):
    resp = client.post("/api/v1/athletes", json=_athlete_payload(club, ci="  1234567-1a "))
    assert (resp.status_code, resp.json()["ci"]) == (201, "1234567-1A")

    url = f"/api/v1/athletes/{athlete['id']}"
    assert client.patch(url, json={"ci": " 7654321-1a "}).json()["ci"] == "7654321-1A"
    assert client.patch(url, json={"ci": "7654321", "has_no_ci": False}).json()["ci"] == "7654321"


def test_ci_is_unique_ignoring_case_and_spaces_but_the_complement_makes_another_person(client, club, athlete):
    assert client.post("/api/v1/athletes", json=_athlete_payload(club, ci="7654321")).status_code == 201
    assert client.post("/api/v1/athletes", json=_athlete_payload(club, name="Otra", ci="7654321-1A")).status_code == 201

    duplicate = client.post("/api/v1/athletes", json=_athlete_payload(club, name="Otra Más", ci=" 7654321-1a"))
    own = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"ci": athlete["ci"]})
    taken = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"ci": "7654321"})

    assert (duplicate.status_code, duplicate.json()["detail"]) == (409, CI_TAKEN)
    assert own.status_code == 200
    assert (taken.status_code, taken.json()["detail"]) == (409, CI_TAKEN)


def test_ci_taken_by_a_simultaneous_request_is_409_not_500(client, club, athlete, check_runs_before_the_rival_commits):
    other = client.post("/api/v1/athletes", json=_athlete_payload(club, ci="7654321")).json()
    check_runs_before_the_rival_commits(athletes, "_require_free_ci")
    created = client.post("/api/v1/athletes", json=_athlete_payload(club, name="Otra Más", ci="7654321"))
    check_runs_before_the_rival_commits(athletes, "_require_free_ci")
    updated = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"ci": "7654321", "name": "Juan Cambiado"})

    assert (created.status_code, created.json()["detail"]) == (409, CI_TAKEN)
    assert (updated.status_code, updated.json()["detail"]) == (409, CI_TAKEN)
    assert client.get(f"/api/v1/athletes/{athlete['id']}").json()["name"] == athlete["name"]
    assert [a["id"] for a in client.get("/api/v1/athletes", params={"q": "7654321"}).json()] == [other["id"]]

def test_weight_is_finite_with_one_decimal_at_most(client, club, athlete):
    created = client.post("/api/v1/athletes", json=_athlete_payload(club, weight_kg=48.05))
    updated = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"weight_kg": 48.05})
    infinite_as_nonstandard_json_token = json.dumps(_athlete_payload(club, weight_kg=float("inf")))

    assert created.status_code == updated.status_code == 422
    assert "un decimal como máximo" in created.json()["detail"][0]["msg"]
    assert client.post("/api/v1/athletes", content=infinite_as_nonstandard_json_token, headers={"Content-Type": "application/json"}).status_code == 422
    assert client.post("/api/v1/athletes", json=_athlete_payload(club, weight_kg=48.1)).status_code == 201


def test_declared_weight_is_above_0_and_up_to_300(client, club, athlete):
    url = f"/api/v1/athletes/{athlete['id']}"
    above_0 = {"type": "greater_than", "msg": "Tiene que ser mayor que 0"}
    up_to_300 = {"type": "less_than_equal", "msg": "Tiene que ser 300 o menos"}

    for weight, problem in ((0, above_0), (-3, above_0), (-0.05, above_0), (300.1, up_to_300), (300.05, up_to_300), ("inf", up_to_300), ("nan", up_to_300)):
        for response in (client.post("/api/v1/athletes", json=_athlete_payload(club, weight_kg=weight)), client.patch(url, json={"weight_kg": weight})):
            [received] = response.json()["detail"]
            assert (response.status_code, received["loc"], received | problem) == (422, ["body", "weight_kg"], received), weight
    for weight in (0.1, 300):
        assert client.patch(url, json={"weight_kg": weight}).json()["weight_kg"] == weight


def test_an_athlete_saved_before_the_weight_limits_is_still_shown(client, athlete, db_session):
    db_session.get(Athlete, athlete["id"]).weight_kg = 400
    db_session.commit()

    assert client.get(f"/api/v1/athletes/{athlete['id']}").json()["weight_kg"] == 400
    assert client.patch(f"/api/v1/athletes/{athlete['id']}", json={"name": "Otro"}).status_code == 200


def test_update_changes_only_the_sent_fields_and_ignores_null_outside_ci(client, athlete):
    url = f"/api/v1/athletes/{athlete['id']}"
    other_club = client.post("/api/v1/clubs", json={"name": "Dojang Norte"}).json()

    renamed = client.patch(url, json={"name": "Juan Pérez Mamani"})
    nulls = client.patch(url, json={"name": None, "weight_kg": None})
    moved = client.patch(url, json={"club_id": other_club["id"]})

    assert renamed.status_code == nulls.status_code == moved.status_code == 200
    assert renamed.json() == nulls.json() == {**athlete, "name": "Juan Pérez Mamani"}
    assert moved.json()["club"]["name"] == "Dojang Norte"


def test_height_is_optional_editable_and_bounded(client, club, athlete):
    without = client.post("/api/v1/athletes", json=_athlete_payload(club, ci=None, has_no_ci=True))
    with_height = client.post("/api/v1/athletes", json=_athlete_payload(club, name="Alta", height_cm=152))
    url = f"/api/v1/athletes/{athlete['id']}"

    assert (without.status_code, without.json()["height_cm"]) == (201, None)
    assert (with_height.status_code, with_height.json()["height_cm"]) == (201, 152)
    assert client.patch(url, json={"height_cm": 160}).json()["height_cm"] == 160
    assert client.patch(url, json={"name": "Otro Nombre"}).json()["height_cm"] == 160
    assert client.patch(url, json={"height_cm": None}).json()["height_cm"] is None
    for height in [49, 251, 150.5]:
        assert client.post("/api/v1/athletes", json=_athlete_payload(club, ci=None, has_no_ci=True, height_cm=height)).status_code == 422
        assert client.patch(url, json={"height_cm": height}).status_code == 422


def test_grade_is_required_takes_only_the_fixed_values_and_can_be_edited(client, club, athlete):
    payload = _athlete_payload(club)
    del payload["grade"]

    missing = client.post("/api/v1/athletes", json=payload)

    assert (missing.status_code, missing.json()["detail"][0]["loc"]) == (422, ["body", "grade"])
    assert client.post("/api/v1/athletes", json=_athlete_payload(club, grade="verde")).status_code == 422
    edited = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"grade": "dan"})
    assert (edited.status_code, edited.json()["grade"]) == (200, "dan")


def test_update_that_still_fits_keeps_the_registration(client, athlete, category):
    _register(client, athlete, category)

    for change in [{"weight_kg": 41}, {"grade": "kup_7"}, {"birth_date": "2012-12-31"}]:
        assert client.patch(f"/api/v1/athletes/{athlete['id']}", json=change).status_code == 200
        assert len(_registrations(client, category)) == 1, change


@pytest.mark.parametrize("change", [{"weight_kg": 50}, {"gender": "female"}, {"grade": "kup_5"}])
def test_update_that_no_longer_fits_needs_confirmation_and_then_moves_the_registration(client, athlete, category, change):
    registration = _register(client, athlete, category)
    url = f"/api/v1/athletes/{athlete['id']}"

    unconfirmed = client.patch(url, json=change)

    assert unconfirmed.status_code == 409
    assert "Este cambio retira al atleta de: Principiantes · Cadete · Masculino · 37.1–41 kg (Copa Nacional)" in unconfirmed.json()["detail"]
    assert client.get(url).json() == _as_get_without_write_only_warnings(athlete)
    assert len(_registrations(client, category)) == 1

    resp = client.patch(url, params={"confirm_withdrawal": True}, json=change)

    assert resp.status_code == 200
    body = resp.json()
    assert {k: body[k] for k in _as_get_without_write_only_warnings(athlete)} == {**_as_get_without_write_only_warnings(athlete), **change}
    assert _registrations(client, category) == []
    moved = client.get("/api/v1/registrations").json()
    assert [(r["id"], r["weigh_in_status"]) for r in moved] == [(registration["id"], "pending")]
    assert body["moved_registrations"] == [{"registration_id": registration["id"], "category_id": moved[0]["category"]["id"]}]
    assert body["withdrawn_category_ids"] == []


def test_confirmed_update_withdraws_the_athlete_when_it_fits_no_category_of_the_tournament(client, athlete, category):
    _register(client, athlete, category)

    resp = client.patch(
        f"/api/v1/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"birth_date": "2040-01-01"}
    )

    assert resp.status_code == 200
    assert (resp.json()["moved_registrations"], resp.json()["withdrawn_category_ids"]) == ([], [category["id"]])
    assert client.get("/api/v1/registrations").json() == []


def test_in_progress_only_changes_that_still_fit_are_allowed(client, athlete, category, tournament, set_tournament_status):
    _register(client, athlete, category)
    set_tournament_status(client, tournament["id"], "in_progress")
    url = f"/api/v1/athletes/{athlete['id']}"

    for change, params in [({"weight_kg": 50}, {"confirm_withdrawal": True}), ({"gender": "female"}, {"confirm_withdrawal": True}), ({"birth_date": "2010-01-01"}, {})]:
        resp = client.patch(url, params=params, json=change)
        assert resp.status_code == 409, change
        assert "torneo «Copa Nacional»" in resp.json()["detail"]
        assert client.get(url).json() == _as_get_without_write_only_warnings(athlete)

    still_fits = client.patch(url, json={"weight_kg": 41})
    other_fields = client.patch(url, json={"name": "Juan P.", "grade": "kup_7", "weight_kg": 41, "gender": "male"})

    assert (still_fits.status_code, still_fits.json()) == (200, {**athlete, "weight_kg": 41})
    assert (other_fields.status_code, other_fields.json()["grade"]) == (200, "kup_7")
    assert len(_registrations(client, category)) == 1


def test_only_tournaments_with_open_registration_withdraw_the_athlete(
    client, athlete, category, tournament, set_tournament_status, find_category
):
    _register(client, athlete, category)
    set_tournament_status(client, tournament["id"], "finished")
    url = f"/api/v1/athletes/{athlete['id']}"

    finished_tournament_needs_no_confirmation = client.patch(url, json={"weight_kg": 50})

    assert finished_tournament_needs_no_confirmation.status_code == 200
    assert len(_registrations(client, category)) == 1

    client.patch(url, json={"weight_kg": athlete["weight_kg"]})
    next_tournament = client.post(
        "/api/v1/tournaments", json={"name": "Copa Siguiente", "date": "2027-03-01", "location": "La Paz"}
    ).json()
    set_tournament_status(client, next_tournament["id"], "registration_open")
    next_category = find_category(next_tournament["id"], "male", "Junior", "Hasta 48 kg")
    _register(client, athlete, next_category)

    resp = client.patch(url, params={"confirm_withdrawal": True}, json={"weight_kg": 50})

    assert resp.status_code == 200
    assert len(_registrations(client, category)) == 1
    assert _registrations(client, next_category) == []


def test_search_by_name_or_ci_ignores_case_accents_and_spaces(client, club):
    for name, ci in [("Ana Pérez", "1234567"), ("Luis Núñez", "7654321-1A"), ("María Quispe", None)]:
        client.post("/api/v1/athletes", json=_athlete_payload(club, name=name, ci=ci, has_no_ci=ci is None))

    def search(q):
        resp = client.get("/api/v1/athletes", params={"q": q})
        assert resp.status_code == 200
        return [athlete["name"] for athlete in resp.json()]

    everyone_by_name = ["Ana Pérez", "Luis Núñez", "María Quispe"]
    assert [a["name"] for a in client.get("/api/v1/athletes").json()] == everyone_by_name
    assert search("") == search("   ") == everyone_by_name
    for q in ["perez", "PÉREZ", "pérez", "  ana  ", "a pe", "1234567", "2345"]:
        assert search(q) == ["Ana Pérez"], q
    for q in ["nunez", "núñez", "7654321-1a", "-1A"]:
        assert search(q) == ["Luis Núñez"], q
    assert search("quispe") == ["María Quispe"]
    athlete_without_ci_is_not_found_by_none = search("none")
    assert athlete_without_ci_is_not_found_by_none == []
    assert search("zzz") == []


def _eligible_categories(client, athlete, tournament):
    return client.get(f"/api/v1/athletes/{athlete['id']}/eligible-categories", params={"tournament_id": tournament["id"]})


def test_eligible_categories_are_the_ones_of_the_requested_tournament_where_the_athlete_fits(
    client, club, athlete, tournament, category, db_session
):
    other = client.post("/api/v1/tournaments", json={"name": "Otra Copa", "date": "2026-12-01", "location": "Sucre"}).json()
    ana = client.post("/api/v1/athletes", json=_athlete_payload(club)).json()
    db_session.execute(delete(Category).where(Category.gender == Gender.FEMALE))
    db_session.commit()

    in_other = _eligible_categories(client, athlete, other)

    here = _eligible_categories(client, athlete, tournament).json()
    assert [c["id"] for c in here if c["discipline"] == "sparring"] == [category["id"]]
    assert [c["discipline"] for c in here].count("poomsae") == 1
    assert in_other.status_code == 200
    assert category["id"] not in [c["id"] for c in in_other.json()]
    assert all(c["tournament_id"] == other["id"] for c in in_other.json())
    assert _eligible_categories(client, ana, tournament).json() == []


def test_eligible_categories_errors(client, anon_client, athlete, tournament):
    no_athlete = client.get("/api/v1/athletes/9999/eligible-categories", params={"tournament_id": tournament["id"]})
    no_tournament = client.get(f"/api/v1/athletes/{athlete['id']}/eligible-categories", params={"tournament_id": 9999})

    assert (no_athlete.status_code, no_athlete.json()["detail"]) == (404, "Atleta no encontrado")
    assert (no_tournament.status_code, no_tournament.json()["detail"]) == (404, "Torneo no encontrado")
    assert client.get(f"/api/v1/athletes/{athlete['id']}/eligible-categories").status_code == 422
    assert _eligible_categories(anon_client, athlete, tournament).status_code == 401
