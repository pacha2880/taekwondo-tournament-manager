"""Sin token se ocultan los torneos en preparación y la lista de inscritos antes del Pesaje."""

DRAFT_PATHS = [  # (ruta, ¿con token responde 200?): la llave de un torneo sin sortear es 404 también con token
    ("/api/v1/tournaments/{t}", True),
    ("/api/v1/tournaments/{t}/category-structure", True),
    ("/api/v1/categories/{c}", True),
    ("/api/v1/categories/{c}/registrants", True),
    ("/api/v1/categories/{c}/bracket", False),
]


def test_a_draft_tournament_is_404_without_token_and_readable_with_token(anon_client, client, draft_tournament):
    draft_category = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()[0]

    for path, readable_with_token in DRAFT_PATHS:
        url = path.format(t=draft_tournament["id"], c=draft_category["id"])
        assert anon_client.get(url).status_code == 404, path
        if readable_with_token:
            assert client.get(url).status_code == 200, path


def test_draft_tournament_is_hidden_from_lists_without_token(anon_client, client, tournament):
    draft_tournament = client.post(
        "/api/v1/tournaments", json={"name": "Otra", "date": "2026-12-01", "location": "La Paz"}
    ).json()
    ids = [t["id"] for t in anon_client.get("/api/v1/tournaments").json()]
    assert ids == [tournament["id"]]
    assert draft_tournament["id"] in [t["id"] for t in client.get("/api/v1/tournaments").json()]

    visible = {c["tournament_id"] for c in anon_client.get("/api/v1/categories").json()}
    assert visible == {tournament["id"]}
    assert anon_client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json() == []
    assert draft_tournament["id"] in {c["tournament_id"] for c in client.get("/api/v1/categories").json()}


def test_registrants_and_has_registrants_are_published_from_weigh_in(
    anon_client, client, club, category, register_n_athletes, set_tournament_status
):
    register_n_athletes(client, club, category, 1)  # sin combates: el torneo puede finalizar
    tournament_id = category["tournament_id"]
    registrants = f"/api/v1/categories/{category['id']}/registrants"
    categories = "/api/v1/categories"

    hidden = anon_client.get(registrants)
    assert (hidden.status_code, hidden.json()["detail"]) == (403, "La lista de inscritos se publica al cerrar las inscripciones")
    assert anon_client.get(categories, params={"has_registrants": True}).status_code == 403
    assert anon_client.get(categories, params={"has_registrants": True, "tournament_id": tournament_id}).status_code == 403
    assert client.get(categories, params={"has_registrants": True}).status_code == 200
    assert len(client.get(registrants).json()) == 1

    for status in ("weigh_in", "in_progress", "finished"):
        set_tournament_status(client, tournament_id, status)
        assert anon_client.get(registrants).status_code == 200, status
        assert len(client.get(registrants).json()) == 1, status
        with_registrants = anon_client.get(categories, params={"has_registrants": True, "tournament_id": tournament_id})
        assert [c["id"] for c in with_registrants.json()] == [category["id"]], status
