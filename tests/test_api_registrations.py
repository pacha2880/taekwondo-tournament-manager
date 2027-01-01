from sqlalchemy import select

from app.models import Athlete, Category, Gender, Grade


def _create_athlete(client, club, **fields):
    data = {
        "name": "Atleta Prueba",
        "has_no_ci": True,
        "birth_date": "2012-05-01",
        "gender": "male",
        "grade": "kup_6",
        "weight_kg": 40.5,
        "club_id": club["id"],
        **fields,
    }
    return client.post("/api/v1/athletes", json=data).json()


def _force_grade_that_the_patch_rejects_with_a_registration_that_no_longer_fits(db_session, athlete_id, grade):
    db_session.get(Athlete, athlete_id).grade = grade
    db_session.commit()


def _register(client, athlete, category):
    return client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})


def test_register_list_and_delete_frees_the_athlete_who_cannot_enter_two_categories_of_a_tournament(client, db_session, athlete, category, tournament, find_category):
    resp = _register(client, athlete, category)
    assert resp.status_code == 201
    assert resp.json()["athlete"]["id"] == athlete["id"]
    assert resp.json()["category"]["id"] == category["id"]
    same_registration_again = _register(client, athlete, category)
    assert same_registration_again.status_code == 409
    assert _register(client, {"id": 999}, category).status_code == 404

    other_tournament = client.post(
        "/api/v1/tournaments", json={"name": "Copa Otra", "date": "2026-12-01", "location": "La Paz"}
    ).json()
    every = client.get("/api/v1/registrations")
    assert every.status_code == 200
    assert [r["athlete"]["id"] for r in every.json()] == [athlete["id"]]
    mine = client.get("/api/v1/registrations", params={"tournament_id": tournament["id"]}).json()
    assert [r["athlete"]["id"] for r in mine] == [athlete["id"]]
    assert client.get("/api/v1/registrations", params={"tournament_id": other_tournament["id"]}).json() == []

    assert client.delete(f"/api/v1/registrations/{resp.json()['id']}").status_code == 204
    assert client.get(f"/api/v1/registrations?category_id={category['id']}").json() == []
    assert client.delete("/api/v1/registrations/999").status_code == 404
    assert _register(client, athlete, category).status_code == 201

    _force_grade_that_the_patch_rejects_with_a_registration_that_no_longer_fits(db_session, athlete["id"], Grade.KUP_5)
    other_category = find_category(tournament["id"], "male", "Cadete", "37.1–41 kg", grade_group="Novatos")
    assert _register(client, athlete, other_category).status_code == 409


def test_the_athlete_must_fit_the_category_gender_weight_age_by_birth_year_and_grade_and_festival_checks_gender_and_age(
    client, db_session, club, category, tournament
):
    def rejected(**fields):
        resp = _register(client, _create_athlete(client, club, **fields), category)
        assert resp.status_code == 422, fields
        return resp.json()["detail"]

    rejected(name="Maria Lopez", gender="female", birth_date="2012-03-01", weight_kg=38)
    rejected(name="Pedro Gomez", weight_kg=50)
    assert rejected(birth_date="2010-01-01") == "La edad del atleta (16) no corresponde a la categoría (Cadete: 12 a 14 años)"
    assert "La edad del atleta (11)" in rejected(birth_date="2015-06-01")
    assert rejected(grade="kup_4") == "El grado del atleta no corresponde al grupo «Principiantes» de la categoría"
    birth_year_and_grade_group_edges_that_fit = [
        ("Enero", {"birth_date": "2014-01-01"}), ("Diciembre", {"birth_date": "2014-12-31"}),
        ("Kup 10", {"grade": "kup_10"}), ("Kup 6", {"grade": "kup_6"}),
    ]
    for name, fields in birth_year_and_grade_group_edges_that_fit:
        assert _register(client, _create_athlete(client, club, name=name, **fields), category).status_code == 201, name

    festival = db_session.scalars(
        select(Category).where(
            Category.tournament_id == tournament["id"], Category.age_label == "Festival", Category.gender == Gender.MALE
        )
    ).one()
    child = _create_athlete(client, club, name="Niño", birth_date="2018-03-01", grade="kup_1", weight_kg=70)
    assert _register(client, child, {"id": festival.id}).status_code == 201
    older = _create_athlete(client, club, name="Mayor", birth_date="2014-03-01")
    assert _register(client, older, {"id": festival.id}).status_code == 422


def test_registrations_are_closed_in_draft_in_progress_and_finished(
    client, club, athlete, find_category, draft_tournament, set_tournament_status
):
    category = find_category(draft_tournament["id"], "male", "Cadete", "37.1–41 kg")
    latecomer = _create_athlete(client, club, name="Tarde")
    closed = []
    closed.append(_register(client, athlete, category))
    set_tournament_status(client, draft_tournament["id"], "registration_open")
    registration = _register(client, athlete, category).json()
    for status in ("in_progress", "finished"):
        set_tournament_status(client, draft_tournament["id"], status)
        closed.append(_register(client, latecomer, category))
        closed.append(client.delete(f"/api/v1/registrations/{registration['id']}"))

    for resp in closed:
        assert resp.status_code == 409
        assert resp.json()["detail"] == "Las inscripciones no están abiertas"
