"""Categorías de poomsae e inscripción por modalidad (tablas de la 0.14.0 en docs/BACKLOG.md)."""

import pytest

API = "/api/v1"


def _categories(client, tournament, **params):
    return client.get(f"{API}/categories", params={"tournament_id": tournament["id"], **params}).json()


@pytest.fixture()
def poomsae(client, tournament):
    """Las de poomsae del torneo, por (grupo, edad, género)."""
    return {(c["grade_group_name"], c["age_label"], c["gender"]): c for c in _categories(client, tournament, discipline="poomsae")}


@pytest.fixture()
def poomsae_category(poomsae):
    return poomsae[("Principiantes", "Cadete", "male")]


def _register(client, athlete, category):
    return client.post(f"{API}/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})


def _athlete(client, club, ci, **fields):
    body = {"name": f"Atleta {ci}", "ci": ci, "birth_date": "2012-05-01", "gender": "male", "grade": "kup_6", "weight_kg": 40.5, "club_id": club["id"]}
    return client.post(f"{API}/athletes", json={**body, **fields}).json()


# --- Categorías de poomsae ---


def test_caso_1_new_tournament_has_30_poomsae_categories_besides_212(client, tournament, poomsae):
    assert len(poomsae) == 30
    assert len(_categories(client, tournament)) == 242
    assert len(_categories(client, tournament, discipline="sparring")) == 212
    assert {c["discipline"] for c in poomsae.values()} == {"poomsae"}


def test_caso_2_festival_has_no_poomsae(poomsae):
    assert "Festival" not in {c["age_label"] for c in poomsae.values()}


def test_caso_3_poomsae_fields(poomsae_category):
    c = poomsae_category
    assert (c["min_weight"], c["max_weight"], c["weight_label"]) == (None, None, "Todos los pesos")
    assert (c["min_age"], c["max_age"]) == (12, 14)
    assert c["grade_group_name"] == "Principiantes" and c["grade_group_id"] is not None
    assert (c["has_bracket"], c["is_festival"]) == (False, False)


def test_caso_4_poomsae_name(poomsae_category):
    assert poomsae_category["name"] == "Poomsae · Principiantes · Cadete · Masculino"


def test_caso_5_structure_put_recalculates_poomsae(client, draft_tournament):
    before = {c["id"] for c in _categories(client, draft_tournament, discipline="poomsae")}
    structure = client.get(f"{API}/tournaments/{draft_tournament['id']}/category-structure").json()
    body = {"grade_groups": structure["grade_groups"], "age_divisions": structure["age_divisions"][1:]}

    # Solo pesos: no toca las de poomsae.
    body["age_divisions"][0]["weight_limits"]["male"] = [30, 40]
    assert client.put(f"{API}/tournaments/{draft_tournament['id']}/category-structure", json=body).status_code == 200
    assert {c["id"] for c in _categories(client, draft_tournament, discipline="poomsae")} == before

    # Un grupo menos: quedan 2 × 5 × 2 = 20, las que siguen conservan su id.
    del body["grade_groups"][1]
    assert client.put(f"{API}/tournaments/{draft_tournament['id']}/category-structure", json=body).status_code == 200
    after = {c["id"] for c in _categories(client, draft_tournament, discipline="poomsae")}
    assert len(after) == 20 and after < before


def test_caso_6_preview_includes_poomsae(client, draft_tournament):
    structure = client.get(f"{API}/tournaments/{draft_tournament['id']}/category-structure").json()
    body = {"grade_groups": structure["grade_groups"], "age_divisions": structure["age_divisions"][1:]}
    resp = client.put(f"{API}/tournaments/{draft_tournament['id']}/category-structure", params={"validate_only": "true"}, json=body)
    previews = resp.json()["categories"]
    assert sum(p["discipline"] == "poomsae" for p in previews) == 30
    assert len(previews) == 242


def test_caso_7_discipline_filter(client, tournament):
    assert {c["discipline"] for c in _categories(client, tournament, discipline="sparring")} == {"sparring"}
    assert {c["discipline"] for c in _categories(client, tournament)} == {"sparring", "poomsae"}
    assert client.get(f"{API}/categories", params={"discipline": "otra"}).status_code == 422


# --- Inscripción en las dos modalidades ---


def test_caso_1_register_in_sparring_and_poomsae(client, athlete, category, poomsae_category):
    assert _register(client, athlete, category).status_code == 201
    assert _register(client, athlete, poomsae_category).status_code == 201


def test_caso_2_second_sparring_category_rejected(client, db_session, athlete, category, tournament, find_category):
    from app.models import Athlete

    _register(client, athlete, category)
    db_session.get(Athlete, athlete["id"]).weight_kg = 43  # el PATCH no deja una inscripción que ya no encaja
    db_session.commit()
    other = find_category(tournament["id"], "male", "Cadete", "41.1–45 kg")
    resp = _register(client, athlete, other)
    assert (resp.status_code, resp.json()["detail"]) == (409, "El atleta ya está inscrito en otra categoría de combate de este torneo")


def test_caso_3_second_poomsae_category_rejected(client, db_session, athlete, poomsae_category, poomsae):
    from app.models import Athlete, Grade

    _register(client, athlete, poomsae_category)
    db_session.get(Athlete, athlete["id"]).grade = Grade.KUP_5
    db_session.commit()
    resp = _register(client, athlete, poomsae[("Novatos", "Cadete", "male")])
    assert (resp.status_code, resp.json()["detail"]) == (409, "El atleta ya está inscrito en otra categoría de poomsae de este torneo")


def test_caso_4_same_category_twice(client, athlete, poomsae_category):
    _register(client, athlete, poomsae_category)
    resp = _register(client, athlete, poomsae_category)
    assert (resp.status_code, resp.json()["detail"]) == (409, "El atleta ya está inscrito en esta categoría")


def test_caso_5_poomsae_fit_ignores_weight_but_not_gender_age_or_grade(client, club, poomsae_category):
    assert _register(client, _athlete(client, club, "5000001", weight_kg=90), poomsae_category).status_code == 201
    assert _register(client, _athlete(client, club, "5000002", gender="female"), poomsae_category).status_code == 422
    assert _register(client, _athlete(client, club, "5000003", birth_date="2000-01-01"), poomsae_category).status_code == 422
    assert _register(client, _athlete(client, club, "5000004", grade="kup_3"), poomsae_category).status_code == 422


def test_caso_6_poomsae_registration_needs_no_weigh_in(client, athlete, poomsae_category):
    assert _register(client, athlete, poomsae_category).json()["weigh_in_status"] == "not_required"


def test_caso_7_weight_on_poomsae_registration_rejected(client, athlete, poomsae_category, tournament, set_tournament_status):
    registration = _register(client, athlete, poomsae_category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    resp = client.post(f"{API}/registrations/{registration['id']}/weigh-in", json={"weight_kg": 40})
    assert (resp.status_code, resp.json()["detail"]) == (409, "Esta inscripción no necesita pesaje")


def test_caso_8_start_leaves_poomsae_alone_and_builds_no_bracket(client, club, tournament, poomsae_category, set_tournament_status):
    first, second = _athlete(client, club, "5100001"), _athlete(client, club, "5100002")
    ids = [_register(client, a, poomsae_category).json()["id"] for a in (first, second)]
    set_tournament_status(client, tournament["id"], "weigh_in")

    started = client.post(f"{API}/tournaments/{tournament['id']}/start").json()

    assert started["not_weighed_in"] == []
    statuses = {r["id"]: r["weigh_in_status"] for r in client.get(f"{API}/registrations", params={"category_id": poomsae_category["id"]}).json()}
    assert [statuses[i] for i in ids] == ["not_required"] * 2
    assert client.get(f"{API}/categories/{poomsae_category['id']}").json()["has_bracket"] is False


def test_caso_9_sparring_disqualification_keeps_poomsae(client, athlete, category, poomsae_category, tournament, set_tournament_status):
    sparring = _register(client, athlete, category).json()
    poomsae_registration = _register(client, athlete, poomsae_category).json()
    set_tournament_status(client, tournament["id"], "weigh_in")
    client.post(f"{API}/registrations/{sparring['id']}/weigh-in", json={"weight_kg": 50})
    assert client.post(f"{API}/tournaments/{tournament['id']}/start").status_code == 200
    statuses = {r["id"]: r["weigh_in_status"] for r in client.get(f"{API}/registrations").json()}
    assert statuses[sparring["id"]] == "disqualified"
    assert statuses[poomsae_registration["id"]] == "not_required"


def test_caso_10_weight_change_keeps_poomsae_but_grade_change_withdraws(client, athlete, poomsae_category):
    registration = _register(client, athlete, poomsae_category).json()
    url = f"{API}/athletes/{athlete['id']}"

    resp = client.patch(url, json={"weight_kg": 70})
    assert resp.status_code == 200 and resp.json()["moved_registrations"] == []
    assert len(client.get(f"{API}/registrations").json()) == 1

    assert client.patch(url, json={"grade": "kup_3"}).status_code == 409
    resp = client.patch(url, params={"confirm_withdrawal": True}, json={"grade": "kup_3"})
    assert resp.status_code == 200
    moved = resp.json()["moved_registrations"]
    assert [m["registration_id"] for m in moved] == [registration["id"]]
    new_category = client.get(f"{API}/categories/{moved[0]['category_id']}").json()
    assert new_category["discipline"] == "poomsae"  # solo se mira la misma modalidad


def test_caso_10b_move_never_crosses_modality(client, athlete, poomsae_category, db_session):
    from app.models import Category, Discipline

    _register(client, athlete, poomsae_category)
    client.patch(f"{API}/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"gender": "female"})
    for registration in client.get(f"{API}/registrations").json():
        assert db_session.get(Category, registration["category"]["id"]).discipline == Discipline.POOMSAE


def test_caso_11_change_category_only_within_the_modality(client, athlete, category, poomsae_category, poomsae):
    registration = _register(client, athlete, poomsae_category).json()
    resp = client.patch(f"{API}/registrations/{registration['id']}", json={"category_id": category["id"]})
    assert resp.status_code == 422
    other = poomsae[("Principiantes", "Infantil", "male")]
    assert client.patch(f"{API}/registrations/{registration['id']}", json={"category_id": other["id"]}).status_code == 422  # no encaja por edad
    client.patch(f"{API}/athletes/{athlete['id']}", params={"confirm_withdrawal": True}, json={"grade": "kup_5"})
    assert client.get(f"{API}/registrations").json()[0]["category"]["grade_group_name"] == "Novatos"


# --- Área ---


def test_area_caso_1_and_4_poomsae_category_gets_an_area(client, tournament, poomsae_category):
    area = client.get(f"{API}/tournaments/{tournament['id']}/areas").json()[0]
    resp = client.put(f"{API}/tournaments/{tournament['id']}/category-areas", json={"area_id": area["id"], "category_ids": [poomsae_category["id"]]})
    assert resp.status_code == 200 and resp.json()[0]["id"] == poomsae_category["id"]
    assert client.get(f"{API}/categories/{poomsae_category['id']}").json()["area_id"] == area["id"]
    assert client.delete(f"{API}/areas/{area['id']}").status_code == 204
    assert client.get(f"{API}/categories/{poomsae_category['id']}").json()["area_id"] is None


def test_area_caso_2_selector_with_discipline_filter(client, tournament):
    area = client.get(f"{API}/tournaments/{tournament['id']}/areas").json()[0]
    structure = client.get(f"{API}/tournaments/{tournament['id']}/category-structure").json()
    division = next(d["id"] for d in structure["age_divisions"] if d["name"] == "Cadete")
    url = f"{API}/tournaments/{tournament['id']}/category-areas"

    both = client.put(url, json={"area_id": area["id"], "age_division_id": division}).json()
    assert {c["discipline"] for c in both} == {"sparring", "poomsae"}

    only = client.put(url, json={"area_id": None, "age_division_id": division, "discipline": "poomsae"}).json()
    assert {c["discipline"] for c in only} == {"poomsae"} and len(only) == 6


def test_area_caso_3_start_neither_queues_nor_assigns_poomsae(client, club, tournament, poomsae_category, set_tournament_status):
    for ci in ("5200001", "5200002"):
        _register(client, _athlete(client, club, ci), poomsae_category)
    set_tournament_status(client, tournament["id"], "in_progress")
    assert client.get(f"{API}/categories/{poomsae_category['id']}").json()["area_id"] is None
    for area in client.get(f"{API}/tournaments/{tournament['id']}/areas").json():
        assert client.get(f"{API}/areas/{area['id']}/queue").json() == []


def test_categorias_caso_8_a_draft_tournament_without_poomsae_gets_them_on_the_next_put(client, db_session, draft_tournament):
    from sqlalchemy import delete

    from app.models import Category, Discipline

    db_session.execute(delete(Category).where(Category.tournament_id == draft_tournament["id"], Category.discipline == Discipline.POOMSAE))
    db_session.commit()
    assert _categories(client, draft_tournament, discipline="poomsae") == []

    structure = client.get(f"{API}/tournaments/{draft_tournament['id']}/category-structure").json()
    body = {"grade_groups": structure["grade_groups"], "age_divisions": structure["age_divisions"][1:]}
    assert client.put(f"{API}/tournaments/{draft_tournament['id']}/category-structure", json=body).status_code == 200
    assert len(_categories(client, draft_tournament, discipline="poomsae")) == 30


def test_area_caso_4_in_progress_changing_or_deleting_the_area_keeps_queues(client, club, tournament, poomsae_category, set_tournament_status):
    _register(client, _athlete(client, club, "5300001"), poomsae_category)
    set_tournament_status(client, tournament["id"], "in_progress")
    areas = client.get(f"{API}/tournaments/{tournament['id']}/areas").json()
    url = f"{API}/tournaments/{tournament['id']}/category-areas"
    assert client.put(url, json={"area_id": areas[0]["id"], "category_ids": [poomsae_category["id"]]}).status_code == 200
    assert client.put(url, json={"area_id": areas[1]["id"], "category_ids": [poomsae_category["id"]]}).status_code == 200
    assert client.delete(f"{API}/areas/{areas[1]['id']}").status_code == 204
    assert client.get(f"{API}/categories/{poomsae_category['id']}").json()["area_id"] is None
    assert client.get(f"{API}/areas/{areas[0]['id']}/queue").json() == []


def test_poomsae_with_one_registrant_is_not_in_podiums_ranking_candidates_or_awards(client, club, tournament, poomsae_category, set_tournament_status):
    athlete = _athlete(client, club, "5400001")
    _register(client, athlete, poomsae_category)
    set_tournament_status(client, tournament["id"], "in_progress")
    base = f"{API}/tournaments/{tournament['id']}"

    assert poomsae_category["id"] not in [p["category_id"] for p in client.get(f"{base}/podiums").json()]
    assert all(row["club_id"] != club["id"] or row["gold"] == 0 for row in client.get(f"{base}/ranking").json())
    assert client.get(f"{base}/exhibition-candidates").json() == []
    awards = client.get(f"{base}/awards")
    assert awards.status_code == 200  # sin medalla de combate: sus filas (como Festival) no traen lugar
    assert [a["place_min"] for a in awards.json() if a["category_id"] == poomsae_category["id"]] == [None]


def test_my_matches_never_lists_poomsae(client, club, tournament, poomsae_category, set_tournament_status):
    athlete = _athlete(client, club, "5500001")
    _register(client, athlete, poomsae_category)
    set_tournament_status(client, tournament["id"], "in_progress")
    assert client.get(f"{API}/tournaments/{tournament['id']}/athletes/{athlete['id']}/matches").json() == []
    assert client.get(f"{API}/tournaments/{tournament['id']}/clubs/{club['id']}/matches").json() == []
