import copy
import json

from app.models import Tournament
from app.services.category_structure import sync_categories


def _structure(client, tournament):
    return client.get(f"/api/v1/tournaments/{tournament['id']}/category-structure")


def _categories(client, tournament, discipline="sparring"):
    return client.get("/api/v1/categories", params={"tournament_id": tournament["id"], "discipline": discipline}).json()


POOMSAE_MEDAL_MINIMUMS = ("poomsae_min_gold", "poomsae_min_silver", "poomsae_min_bronze")


def test_minimos_caso_1_a_new_tournament_starts_with_the_copa_diamante_structure(client, anon_client, tournament):
    read_without_token = anon_client.get(f"/api/v1/tournaments/{tournament['id']}/category-structure")
    assert read_without_token.status_code == 200
    groups, divisions = read_without_token.json()["grade_groups"], read_without_token.json()["age_divisions"]

    assert [(g["name"], g["from_grade"], g["to_grade"]) for g in groups] == [
        ("Principiantes", "kup_10", "kup_6"),
        ("Novatos", "kup_5", "kup_2"),
        ("Avanzados", "kup_1", "dan"),
    ]
    assert all(group[field] is None for group in groups for field in POOMSAE_MEDAL_MINIMUMS)
    assert [(d["name"], d["from_age"], d["to_age"]) for d in divisions] == [
        ("Festival", 0, 9),
        ("Infantil", 10, 11),
        ("Cadete", 12, 14),
        ("Junior", 15, 17),
        ("Mayores", 18, 29),
        ("Senior", 30, None),
    ]
    assert [d["has_weight_divisions"] for d in divisions] == [False, True, True, True, True, True]
    copa_diamante_weight_limits_typed_by_hand = {
        "Festival": {"male": [], "female": []},
        "Infantil": {"male": [26, 29, 32, 35, 38, 41, 44, 47, 50, 53, 56], "female": [26, 29, 32, 35, 38, 41, 44, 47, 50, 53, 56]},
        "Cadete": {"male": [33, 37, 41, 45, 49, 53, 57, 61, 65], "female": [29, 33, 37, 41, 44, 47, 51, 55, 59]},
        "Junior": {"male": [48, 55, 63, 73], "female": [44, 49, 55, 63]},
        "Mayores": {"male": [58, 68, 80], "female": [49, 57, 67]},
        "Senior": {"male": [58, 68, 80], "female": [49, 57, 67]},
    }
    assert {d["name"]: d["weight_limits"] for d in divisions} == copa_diamante_weight_limits_typed_by_hand
    assert client.get("/api/v1/tournaments/999/category-structure").status_code == 404


def test_every_combination_of_the_structure_is_a_category_and_syncing_again_keeps_them(client, tournament, db_session):
    categories = _categories(client, tournament)
    junior_male = [
        c for c in categories
        if c["age_label"] == "Junior" and c["gender"] == "male" and c["grade_group_name"] == "Principiantes"
    ]
    festival = [c for c in categories if c["age_label"] == "Festival"]

    festival_one_per_gender = 2
    grade_groups, genders = 3, 2
    weight_classes = {"Infantil": 12, "Cadete": 10, "Junior": 5, "Mayores": 4, "Senior": 4}
    assert len(categories) == festival_one_per_gender + grade_groups * genders * sum(weight_classes.values())
    assert [(c["weight_label"], c["min_weight"], c["max_weight"]) for c in junior_male] == [
        ("Hasta 48 kg", None, 48),
        ("48.1–55 kg", 48.1, 55),
        ("55.1–63 kg", 55.1, 63),
        ("63.1–73 kg", 63.1, 73),
        ("Más de 73 kg", 73.1, None),
    ]
    assert {(c["min_age"], c["max_age"], c["rounds_to_win"]) for c in junior_male} == {(15, 17, 2)}
    assert sorted(c["gender"] for c in festival) == ["female", "male"]
    assert {(c["min_age"], c["max_age"], c["weight_label"], c["min_weight"], c["max_weight"]) for c in festival} == {
        (0, 9, "Todos los pesos", None, None)
    }

    sync_categories(db_session, db_session.get(Tournament, tournament["id"]))
    db_session.commit()

    assert sorted(c["id"] for c in _categories(client, tournament)) == sorted(c["id"] for c in categories)


def _editable(structure):
    festival, *divisions_without_festival = structure["age_divisions"]
    return {
        "grade_groups": [{"id": g["id"], "name": g["name"], "from_grade": g["from_grade"]} for g in structure["grade_groups"]],
        "age_divisions": [
            {"id": d["id"], "name": d["name"], "from_age": d["from_age"], "weight_limits": copy.deepcopy(d["weight_limits"])}
            for d in divisions_without_festival
        ],
    }


def _put(client, tournament, body, **params):
    body_that_may_carry_nonstandard_infinity = json.dumps(body)
    return client.put(
        f"/api/v1/tournaments/{tournament['id']}/category-structure",
        content=body_that_may_carry_nonstandard_infinity,
        headers={"Content-Type": "application/json"},
        params=params,
    )


def test_moving_a_grade_cut_or_a_weight_limit_keeps_every_category_id_and_updates_its_range(client, draft_tournament):
    before = sorted(c["id"] for c in _categories(client, draft_tournament))
    body = _editable(_structure(client, draft_tournament).json())
    body["grade_groups"][1]["from_grade"] = "kup_4"
    next(d for d in body["age_divisions"] if d["name"] == "Junior")["weight_limits"]["male"] = [50, 55, 63, 73]

    resp = _put(client, draft_tournament, body)

    assert resp.status_code == 200
    assert [(g["from_grade"], g["to_grade"]) for g in resp.json()["grade_groups"]] == [
        ("kup_10", "kup_5"), ("kup_4", "kup_2"), ("kup_1", "dan")
    ]
    after = _categories(client, draft_tournament)
    assert sorted(c["id"] for c in after) == before
    labels = [c["weight_label"] for c in after if c["age_label"] == "Junior" and c["gender"] == "male"]
    assert labels.count("Hasta 50 kg") == 3 and "Hasta 48 kg" not in labels


def test_validate_only_does_not_save_and_removing_a_group_and_adding_an_age_recalculates(client, draft_tournament):
    before = _structure(client, draft_tournament).json()
    body = _editable(before)
    del body["age_divisions"][-1]

    validated = _put(client, draft_tournament, body, validate_only="true")

    assert validated.status_code == 200
    preview = validated.json()["categories"]
    assert len([c for c in preview if c["discipline"] == "sparring"]) == 212 - 3 * 2 * 4
    assert len([c for c in preview if c["discipline"] == "poomsae"]) == 30 - 3 * 2
    assert _structure(client, draft_tournament).json() == before
    assert len(_categories(client, draft_tournament)) == 212

    body = _editable(before)
    body["grade_groups"] = [g for g in body["grade_groups"] if g["name"] != "Novatos"]
    body["age_divisions"].append({"name": "Master", "from_age": 40, "weight_limits": {"male": [70], "female": []}})

    resp = _put(client, draft_tournament, body)

    assert resp.status_code == 200
    festival_one_per_gender, grade_groups_left = 2, 2
    weight_classes_both_genders = {"Infantil": 24, "Cadete": 20, "Junior": 10, "Mayores": 8, "Senior": 8, "Master": 2 + 1}
    expected = festival_one_per_gender + grade_groups_left * sum(weight_classes_both_genders.values())
    assert len(_categories(client, draft_tournament)) == expected
    poomsae = grade_groups_left * 6 * 2
    assert len(resp.json()["categories"]) == expected + poomsae
    assert len(_categories(client, draft_tournament, discipline="poomsae")) == poomsae
    assert resp.json()["age_divisions"][-2]["to_age"] == 39
    assert resp.json()["age_divisions"][-1]["to_age"] is None


def _assert_rejected(client, tournament, change_and_detail_start_pairs, detail_is_whole_text=False):
    before = _structure(client, tournament).json()
    for change, detail in change_and_detail_start_pairs:
        body = _editable(before)
        change(body)

        resp = _put(client, tournament, body)

        assert resp.status_code == 422, detail
        if detail is not None:
            assert resp.json()["detail"] == detail if detail_is_whole_text else resp.json()["detail"].startswith(detail)
    assert _structure(client, tournament).json() == before


def test_an_invalid_structure_or_an_out_of_range_value_is_rejected_without_changes(client, draft_tournament):
    invalid_structures = [
        (lambda b: b["grade_groups"][0].update(from_grade="kup_9"), "El primer grupo de grado tiene que empezar en 10mo Kup"),
        (lambda b: b["grade_groups"][1].update(from_grade="kup_10"), "El grupo «Novatos» tiene que empezar en un grado mayor"),
        (lambda b: b["grade_groups"].pop(), "El último grupo («Avanzados») no se puede quitar"),
        (lambda b: b["grade_groups"][1].update(name="Principiantes"), "Hay grupos de grado con el mismo nombre"),
        (lambda b: b["age_divisions"][0].update(from_age=8), "La primera división de edad tiene que empezar en 10"),
        (lambda b: b["age_divisions"][2].update(from_age=12), "La división «Junior» tiene que empezar en una edad mayor"),
        (lambda b: b["age_divisions"].append({"name": "Festival", "from_age": 50, "weight_limits": {"male": [], "female": []}}),
         "Festival es fijo"),
        (lambda b: b["age_divisions"][0]["weight_limits"].update(male=[30, 26]), "Los pesos masculinos de «Infantil»"),
        (lambda b: b["grade_groups"][0].update(id=999), "Estos ids de grupos de grado no son de este torneo: 999"),
    ]
    out_of_range_values_only_postgres_would_enforce_with_a_500 = [
        (lambda b: b["age_divisions"][0]["weight_limits"].update(female=[26.05]), None),
        (lambda b: b["age_divisions"][-1]["weight_limits"].update(male=[58, float("inf")]), None),
        (lambda b: b["age_divisions"][0]["weight_limits"].update(male=list(range(20, 51))), None),
        (lambda b: b["grade_groups"][0].update(name="x" * 61), None),
        (lambda b: b["age_divisions"][-1].update(name="x" * 61), None),
        (lambda b: b["age_divisions"][-1].update(from_age=121), None),
    ]
    _assert_rejected(
        client, draft_tournament, [*invalid_structures, *out_of_range_values_only_postgres_would_enforce_with_a_500]
    )


def test_minimos_caso_6_the_structure_and_its_minimums_only_change_while_the_tournament_is_a_draft_and_with_login(
    anon_client, client, draft_tournament, set_tournament_status
):
    body = _editable(_structure(client, draft_tournament).json())
    body["grade_groups"][0].update(poomsae_min_gold=7.5)

    assert _put(anon_client, draft_tournament, body).status_code == 401
    for status in ["registration_open", "weigh_in", "in_progress", "finished"]:
        set_tournament_status(client, draft_tournament["id"], status)

        resp = _put(client, draft_tournament, body)

        assert resp.status_code == 409, status
        assert resp.json()["detail"] == "La estructura de categorías solo se cambia con el torneo en preparación"
    assert _structure(client, draft_tournament).json()["grade_groups"][0]["poomsae_min_gold"] is None


def test_minimos_casos_2_3_5_y_7_poomsae_medal_minimums_are_saved_per_grade_group_validated_without_saving_and_cleared_by_omission(
    client, draft_tournament
):
    body = _editable(_structure(client, draft_tournament).json())
    body["grade_groups"][0].update(poomsae_min_bronze=6.25)

    validated = _put(client, draft_tournament, body, validate_only="true")

    assert validated.json()["grade_groups"][0]["poomsae_min_bronze"] == 6.25
    assert _structure(client, draft_tournament).json()["grade_groups"][0]["poomsae_min_bronze"] is None

    body = _editable(_structure(client, draft_tournament).json())
    body["grade_groups"][0].update(poomsae_min_gold=8.1234)
    body["grade_groups"][1].update(poomsae_min_gold=7.5, poomsae_min_silver=7.0, poomsae_min_bronze=6.5)
    body["grade_groups"][2].update(poomsae_min_gold=7, poomsae_min_silver=7, poomsae_min_bronze=7)

    resp = _put(client, draft_tournament, body)

    assert resp.status_code == 200
    groups = _structure(client, draft_tournament).json()["grade_groups"]
    assert [[g[field] for field in POOMSAE_MEDAL_MINIMUMS] for g in groups] == [[8.1234, None, None], [7.5, 7.0, 6.5], [7, 7, 7]]

    body_without_minimums = _editable(_structure(client, draft_tournament).json())
    _put(client, draft_tournament, body_without_minimums)

    assert all(
        g[field] is None
        for g in _structure(client, draft_tournament).json()["grade_groups"]
        for field in POOMSAE_MEDAL_MINIMUMS
    )


def test_minimos_casos_4_y_5_a_minimum_out_of_range_with_more_than_four_decimals_or_going_up_to_bronze_is_422(client, draft_tournament):
    going_up = "Los mínimos de poomsae de «Novatos» no pueden ir de menor a mayor: oro, plata y bronce"

    def gold(value):
        return lambda b: b["grade_groups"][0].update(poomsae_min_gold=float(value))

    def novatos(minimums):
        return lambda b: b["grade_groups"][1].update(minimums)

    _assert_rejected(client, draft_tournament, [
        *[(gold(value), None) for value in (7.12345, -0.5, 10.0001, "Infinity")],
        (novatos({"poomsae_min_gold": 7.0, "poomsae_min_silver": 7.5}), going_up),
        (novatos({"poomsae_min_silver": 6.0, "poomsae_min_bronze": 6.5}), going_up),
        (novatos({"poomsae_min_gold": 6.0, "poomsae_min_bronze": 6.5}), going_up),
    ], detail_is_whole_text=True)
