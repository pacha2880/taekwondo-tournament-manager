import pytest
from sqlalchemy import select

from app.models import Category, Gender

ACCOUNT = "/api/v1/account"


@pytest.fixture()
def ana(account_headers):
    return account_headers("uid-ana", email="ana@example.com")


@pytest.fixture()
def beto(account_headers):
    return account_headers("uid-beto", email="beto@example.com")


def festival_category(db_session, tournament):
    return {"id": db_session.scalars(select(Category).where(
        Category.tournament_id == tournament["id"], Category.age_label == "Festival", Category.gender == Gender.MALE
    )).one().id}


def athlete_payload(club_id, **overrides):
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
    resp = client.post(f"{ACCOUNT}/athletes", headers=headers, json=athlete_payload(club["id"], **overrides))
    assert resp.status_code == expected, resp.text
    return resp.json()


def my_account_id(client, headers):
    return client.get(ACCOUNT, headers=headers).json()["id"]
