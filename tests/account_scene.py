"""Piezas compartidas por los tests de las cuentas (0.13.0)."""

ACCOUNT = "/api/v1/account"


def athlete_payload(club_id, **overrides):
    """Un atleta que encaja en la categoría del fixture `category` (Cadete masculino 37.1–41 kg, kup_6)."""
    return {
        "name": "Mateo Quispe",
        "ci": "4455667",
        "birth_date": "2012-05-01",
        "gender": "male",
        "grade": "kup_6",
        "weight_kg": 40,
        "club_id": club_id,
        **overrides,
    }


def create_my_athlete(client, headers, club, expected=201, **overrides):
    """Crea un atleta con la cuenta de `headers` y devuelve su JSON."""
    resp = client.post(f"{ACCOUNT}/athletes", headers=headers, json=athlete_payload(club["id"], **overrides))
    assert resp.status_code == expected, resp.text
    return resp.json()


def my_account_id(client, headers):
    return client.get(ACCOUNT, headers=headers).json()["id"]
