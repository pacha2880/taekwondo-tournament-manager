def _round(client, match, round_number, red, blue):
    return client.post(
        f"/api/v1/matches/{match['id']}/rounds",
        json={"round_number": round_number, "red_points": red, "blue_points": blue},
    )


def test_rounds_are_numbered_by_the_server_and_a_match_can_go_to_a_third_round(
    client, club, category, tournament, register_n_athletes, generate_bracket, score_rounds
):
    register_n_athletes(client, club, category, 2)
    match = generate_bracket(client, category).json()["matches"][0]

    tied_round = _round(client, match, 1, 5, 5)
    skipping_a_round = _round(client, match, 3, 10, 5)
    assert tied_round.status_code == 422
    assert skipping_a_round.status_code == 409
    not_started = client.get(f"/api/v1/matches/{match['id']}").json()
    assert (not_started["round_scores"], not_started["in_combat"]) == ([], False)
    first = _round(client, match, 1, 10, 5)
    resent_is_rejected_instead_of_saved_as_the_next = _round(client, match, 1, 10, 5)
    assert resent_is_rejected_instead_of_saved_as_the_next.status_code == 409
    assert resent_is_rejected_instead_of_saved_as_the_next.json()["detail"] == "El round que sigue es el 2, no el 1; recargá el combate"
    the_first_round_puts_it_in_combat = client.get(f"/api/v1/matches/{match['id']}").json()
    assert (len(the_first_round_puts_it_in_combat["round_scores"]), the_first_round_puts_it_in_combat["in_combat"]) == (1, True)

    second = _round(client, match, 2, 3, 8)
    assert client.get(f"/api/v1/matches/{match['id']}").json()["status"] == "pending"
    third = _round(client, match, 3, 2, 7)

    assert third.status_code == 201
    assert [resp.json()["round_number"] for resp in (first, second, third)] == [1, 2, 3]
    finished = client.get(f"/api/v1/matches/{match['id']}").json()
    assert (finished["status"], finished["in_combat"]) == ("finished", False)
    assert finished["winner_id"] == match["athlete_blue_id"]
    after_the_match_finished = _round(client, match, 4, 1, 9)
    assert after_the_match_finished.status_code == 409

    client.post(f"/api/v1/tournaments/{tournament['id']}/finish")
    resp = _round(client, match, 4, 10, 5)
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Solo se pueden cargar resultados con el torneo en curso"
    assert client.get("/api/v1/matches/999").status_code == 404


def test_a_match_finishes_after_two_round_wins_and_the_winner_propagates(
    client, club, category, register_n_athletes, generate_bracket, score_rounds
):
    register_n_athletes(client, club, category, 4)
    bracket = generate_bracket(client, category).json()
    semis = [m for m in bracket["matches"] if m["round_number"] == 1]
    final = next(m for m in bracket["matches"] if m["round_number"] == 2)

    final_still_without_both_athletes = _round(client, final, 1, 10, 5)
    assert final_still_without_both_athletes.status_code == 400
    winners = []
    for semi in semis:
        assert score_rounds(client, semi["id"], (10, 2), (8, 3))[-1].status_code == 201
        finished = client.get(f"/api/v1/matches/{semi['id']}").json()
        assert (finished["status"], finished["winner_id"], len(finished["round_scores"])) == (
            "finished", semi["athlete_red_id"], 2
        )
        winners.append(finished["winner_id"])

    updated_final = client.get(f"/api/v1/matches/{final['id']}").json()
    assert updated_final["athlete_red_id"] in winners
    assert updated_final["athlete_blue_id"] in winners
