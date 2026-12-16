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
