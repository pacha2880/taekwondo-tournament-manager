from sqlalchemy import select

from app.models import Athlete, Category, Gender, Grade


def _create_athlete(client, club, **fields):
    data = {
        "name": "Atleta Prueba",
        "birth_date": "2012-05-01",
        "gender": "male",
        "grade": "kup_6",
        "weight_kg": 40.5,
        "club_id": club["id"],
        **fields,
    }
    return client.post("/api/v1/athletes", json=data).json()


def _register(client, athlete, category):
    return client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})


def test_register_list_and_delete_a_registration(client, db_session, athlete, category, tournament, find_category):
    resp = _register(client, athlete, category)
    assert resp.status_code == 201
    assert resp.json()["athlete"]["id"] == athlete["id"]
    assert resp.json()["category"]["id"] == category["id"]
    assert _register(client, athlete, category).status_code == 409  # repetida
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

    # Borrarla libera al atleta.
    assert client.delete(f"/api/v1/registrations/{resp.json()['id']}").status_code == 204
    assert client.get(f"/api/v1/registrations?category_id={category['id']}").json() == []
    assert client.delete("/api/v1/registrations/999").status_code == 404
    assert _register(client, athlete, category).status_code == 201

    # Un atleta no entra en una segunda categoría del mismo torneo.
    db_session.get(Athlete, athlete["id"]).grade = Grade.KUP_5  # el PATCH no lo deja con una inscripción que ya no encaja
    db_session.commit()
    other_category = find_category(tournament["id"], "male", "Cadete", "37.1–41 kg", grade_group="Novatos")
    assert _register(client, athlete, other_category).status_code == 409


def test_the_athlete_must_fit_the_category_gender_weight_age_by_birth_year_and_grade(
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
    # La edad cuenta el año de nacimiento, no la fecha exacta; y los bordes del grupo de grado entran.
    for name, fields in [
        ("Enero", {"birth_date": "2014-01-01"}), ("Diciembre", {"birth_date": "2014-12-31"}),
        ("Kup 10", {"grade": "kup_10"}), ("Kup 6", {"grade": "kup_6"}),
    ]:
        assert _register(client, _create_athlete(client, club, name=name, **fields), category).status_code == 201, name

    # Festival solo revisa género y edad.
    festival = db_session.scalars(
        select(Category).where(
            Category.tournament_id == tournament["id"], Category.age_label == "Festival", Category.gender == Gender.MALE
        )
    ).one()
    child = _create_athlete(client, club, name="Niño", birth_date="2018-03-01", grade="kup_1", weight_kg=70)
    assert _register(client, child, {"id": festival.id}).status_code == 201
    older = _create_athlete(client, club, name="Mayor", birth_date="2014-03-01")
    assert _register(client, older, {"id": festival.id}).status_code == 422


def test_registrations_are_only_open_and_deletable_in_registration_open(
    client, club, athlete, find_category, draft_tournament, set_tournament_status
):
    # En weigh_in el admin sí inscribe y retira (test_api_admin_corrects.py).
    category = find_category(draft_tournament["id"], "male", "Cadete", "37.1–41 kg")
    latecomer = _create_athlete(client, club, name="Tarde")
    closed = []
    closed.append(_register(client, athlete, category))  # draft
    set_tournament_status(client, draft_tournament["id"], "registration_open")
    registration = _register(client, athlete, category).json()
    for status in ("in_progress", "finished"):
        set_tournament_status(client, draft_tournament["id"], status)
        closed.append(_register(client, latecomer, category))
        closed.append(client.delete(f"/api/v1/registrations/{registration['id']}"))

    for resp in closed:
        assert resp.status_code == 409
        assert resp.json()["detail"] == "Las inscripciones no están abiertas"
