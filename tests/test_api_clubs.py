from app.services import clubs

NAME_TAKEN = "Ya existe un club con ese nombre"


def test_create_list_and_duplicate_name(client):
    created = client.post("/api/v1/clubs", json={"name": "Tigres TKD"})
    duplicate = client.post("/api/v1/clubs", json={"name": "Tigres TKD"})
    listed = client.get("/api/v1/clubs")

    assert (created.status_code, created.json()["name"]) == (201, "Tigres TKD")
    assert (duplicate.status_code, duplicate.json()["detail"]) == (409, NAME_TAKEN)
    assert (listed.status_code, listed.json()) == (200, [created.json()])
    assert client.get("/api/v1/clubs/999").status_code == 404


def test_update_club(client, club):
    url = f"/api/v1/clubs/{club['id']}"
    client.post("/api/v1/clubs", json={"name": "Dojang Norte"})

    without_name = client.patch(url, json={"name": None})
    own = client.patch(url, json={"name": club["name"]})
    taken = client.patch(url, json={"name": "Dojang Norte"})
    renamed = client.patch(url, json={"name": "Dojang Renovado"})

    assert (without_name.status_code, without_name.json()) == (200, club)
    assert own.status_code == 200
    assert (taken.status_code, taken.json()["detail"]) == (409, NAME_TAKEN)
    assert (renamed.status_code, renamed.json()) == (200, {"id": club["id"], "name": "Dojang Renovado"})
    assert client.get(url).json()["name"] == "Dojang Renovado"
    assert client.patch("/api/v1/clubs/999", json={"name": "X"}).status_code == 404


def test_a_name_that_only_changes_case_accents_or_spaces_is_the_same_club(client, club):
    client.post("/api/v1/clubs", json={"name": "Tigres del Sur"})
    url = f"/api/v1/clubs/{club['id']}"

    for name in ("tigres del sur", "TÍGRES DEL SUR", "Tigres  del   Sur", " tigres del sur "):
        for response in (client.post("/api/v1/clubs", json={"name": name}), client.patch(url, json={"name": name})):
            assert (response.status_code, response.json()["detail"]) == (409, NAME_TAKEN), name
    own = client.patch(url, json={"name": "DÓJANG central"})

    assert (own.status_code, own.json()["name"]) == (200, "DÓJANG central")
    assert client.post("/api/v1/clubs", json={"name": "Tigres del Sur 2"}).status_code == 201


def test_name_taken_by_a_simultaneous_request_is_409_not_500(client, club, check_runs_before_the_rival_commits):
    rival = client.post("/api/v1/clubs", json={"name": "Dojang Norte"})
    check_runs_before_the_rival_commits(clubs, "_require_free_name")
    created = client.post("/api/v1/clubs", json={"name": "Dojang Norte"})
    check_runs_before_the_rival_commits(clubs, "_require_free_name")
    renamed = client.patch(f"/api/v1/clubs/{club['id']}", json={"name": "Dojang Norte"})

    assert rival.status_code == 201
    assert (created.status_code, created.json()["detail"]) == (409, NAME_TAKEN)
    assert (renamed.status_code, renamed.json()["detail"]) == (409, NAME_TAKEN)
    assert client.get(f"/api/v1/clubs/{club['id']}").json() == club
    assert [c["name"] for c in client.get("/api/v1/clubs").json()].count("Dojang Norte") == 1
