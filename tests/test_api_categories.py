from app.models import Category, Discipline, Gender, GradeGroup


def test_list_categories_by_tournament_grade_group_gender_and_registrants_with_their_names(
    client, club, tournament, category, find_category, register_n_athletes
):
    other = client.post("/api/v1/tournaments", json={"name": "Otro", "date": "2026-12-01", "location": "La Paz"}).json()
    register_n_athletes(client, club, category, 1)
    params = {"tournament_id": tournament["id"]}

    everything = client.get("/api/v1/categories").json()
    listed = client.get("/api/v1/categories", params=params).json()

    assert {c["tournament_id"] for c in everything} == {tournament["id"], other["id"]}
    assert category["id"] in [c["id"] for c in listed]
    assert {c["tournament_id"] for c in listed} == {tournament["id"]}
    assert {c["is_festival"] for c in listed if c["age_label"] == "Festival"} == {True}
    assert {c["is_festival"] for c in listed if c["age_label"] != "Festival"} == {False}
    assert category["is_festival"] is False
    # Las que solo difieren en el grupo de grado tienen nombres distintos; Festival no tiene grupo.
    novices = find_category(tournament["id"], "male", "Cadete", "37.1–41 kg", grade_group="Novatos")
    assert category["name"] == "Principiantes · Cadete · Masculino · 37.1–41 kg"
    assert novices["name"] == "Novatos · Cadete · Masculino · 37.1–41 kg"
    assert (category["grade_group_name"], novices["grade_group_name"]) == ("Principiantes", "Novatos")
    assert category["grade_group_id"] != novices["grade_group_id"]
    assert [(c["name"], c["grade_group_id"], c["grade_group_name"]) for c in listed if c["age_label"] == "Festival" and c["gender"] == "male"] == [
        ("Festival · Masculino · Todos los pesos", None, None)
    ]

    by_group = client.get("/api/v1/categories", params={**params, "grade_group_id": novices["grade_group_id"]}).json()
    by_group_and_gender = client.get(
        "/api/v1/categories", params={**params, "grade_group_id": novices["grade_group_id"], "gender": "female"}
    ).json()
    assert {c["grade_group_name"] for c in by_group} == {"Novatos"}
    assert {c["gender"] for c in by_group} == {"male", "female"}
    assert {(c["grade_group_name"], c["gender"]) for c in by_group_and_gender} == {("Novatos", "female")}
    assert novices["id"] in [c["id"] for c in by_group]
    assert novices["id"] not in [c["id"] for c in by_group_and_gender]
    assert client.get("/api/v1/categories", params={"gender": "otro"}).status_code == 422

    with_registrants = client.get("/api/v1/categories", params={**params, "has_registrants": True}).json()
    without_registrants = client.get("/api/v1/categories", params={**params, "has_registrants": False}).json()
    assert [c["id"] for c in with_registrants] == [category["id"]]
    assert category["id"] not in [c["id"] for c in without_registrants]
    assert len(with_registrants) + len(without_registrants) == len(listed)


def test_registrants_are_public_sorted_by_name_and_has_bracket_tells_whether_it_was_drawn(
    anon_client, client, club, athlete, category, register_n_athletes, set_tournament_status, generate_bracket
):
    url = f"/api/v1/categories/{category['id']}"
    register_n_athletes(client, club, category, 2)
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    set_tournament_status(client, category["tournament_id"], "weigh_in")

    resp = anon_client.get(f"{url}/registrants")

    assert resp.status_code == 200
    assert [r["name"] for r in resp.json()] == ["Atleta 0", "Atleta 1", "Juan Perez"]
    assert resp.json()[-1] == {
        "athlete_id": athlete["id"], "name": "Juan Perez", "club": "Dojang Central", "weigh_in_status": "pending"
    }
    assert anon_client.get("/api/v1/categories/999/registrants").status_code == 404

    before = client.get(url).json()["has_bracket"]
    generate_bracket(client, category)
    after = client.get(url).json()["has_bracket"]
    listed = client.get("/api/v1/categories", params={"tournament_id": category["tournament_id"]}).json()

    assert (before, after) == (False, True)
    assert [c["has_bracket"] for c in listed if c["id"] == category["id"]] == [True]


def _athlete_payload(club, name, **changes):
    return {
        "name": name,
        "birth_date": "2012-05-01",
        "gender": "male",
        "grade": "kup_6",
        "weight_kg": 40.5,
        "club_id": club["id"],
        **changes,
    }


def test_eligible_athletes_are_those_that_fit_registered_or_not_sorted_by_name(anon_client, client, club, athlete, category):
    url = f"/api/v1/categories/{category['id']}/eligible-athletes"
    client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    assert [a["id"] for a in client.get(url).json()] == [athlete["id"]]  # ya inscrito, igual aparece
    client.post("/api/v1/athletes", json=_athlete_payload(club, "Ana Zeta"))
    client.post("/api/v1/athletes", json=_athlete_payload(club, "Abel Alto"))
    for name, change in [
        ("Otro genero", {"gender": "female"}),
        ("Otra edad", {"birth_date": "2000-05-01"}),
        ("Otro grado", {"grade": "kup_1"}),
        ("Otro peso", {"weight_kg": 60}),
    ]:
        assert client.post("/api/v1/athletes", json=_athlete_payload(club, name, **change)).status_code == 201

    resp = client.get(url)

    assert resp.status_code == 200
    assert [a["name"] for a in resp.json()] == ["Abel Alto", "Ana Zeta", "Juan Perez"]
    assert resp.json()[0]["club"]["id"] == club["id"]
    assert anon_client.get(url).status_code == 401
    missing = client.get("/api/v1/categories/9999/eligible-athletes")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Categoría no encontrada"


def test_a_poomsae_category_name_has_the_discipline_and_no_weight():
    category = Category(
        discipline=Discipline.POOMSAE,
        gender=Gender.MALE,
        age_label="Cadete",
        weight_label="Todos los pesos",
        grade_group=GradeGroup(name="Novatos"),
    )

    assert category.name == "Poomsae · Novatos · Cadete · Masculino"
