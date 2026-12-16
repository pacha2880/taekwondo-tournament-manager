def test_the_bracket_is_not_created_by_hand_nor_drawn_with_fewer_than_two_athletes(
    client, club, category, register_n_athletes, generate_bracket
):
    assert client.post(f"/api/v1/categories/{category['id']}/bracket").status_code == 405
    before_the_draw = client.get(f"/api/v1/categories/{category['id']}/bracket")
    assert before_the_draw.status_code == 404
    register_n_athletes(client, club, category, 1)

    assert generate_bracket(client, category).status_code == 404


def test_a_bracket_of_five_athletes_has_three_byes_whose_winners_are_already_in_round_two(
    client, club, category, register_n_athletes, generate_bracket
):
    register_n_athletes(client, club, category, 5)

    resp = generate_bracket(client, category)
    assert resp.status_code == 200
    bracket = resp.json()

    assert bracket["size"] == 8
    matches = bracket["matches"]
    assert len(matches) == 4 + 2 + 1
    round1 = [m for m in matches if m["round_number"] == 1]
    assert len(round1) == 4
    byes = [m for m in round1 if m["status"] == "bye"]
    assert len(byes) == 3
    matches_by_id = {m["id"]: m for m in matches}
    for bye_match in byes:
        next_match = matches_by_id[bye_match["next_match_id"]]
        assert bye_match["winner_id"] is not None
        assert bye_match["winner_id"] in (next_match["athlete_red_id"], next_match["athlete_blue_id"])
    [pending] = [m for m in round1 if m["status"] == "pending"]
    assert pending["athlete_red_id"] is not None
    assert pending["athlete_blue_id"] is not None
    names_without_club = {pending["athlete_red_name"], pending["athlete_blue_name"]}
    assert len(names_without_club) == 2 and names_without_club <= {f"Atleta {i}" for i in range(5)}
    assert client.get(f"/api/v1/categories/{category['id']}/bracket").json()["id"] == bracket["id"]
