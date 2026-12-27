import os
import httpx
import remota
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker
from tests import conftest

place, base = os.environ["OBJETO"].split("/")
http = httpx.Client(base_url=f"http://{place}", headers={"x-test-base": base})
engine = sa.create_engine(f"sqlite+objeto://{place}/{base}")
Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def open_test_database():
    http.post("/wipe").raise_for_status()
    return engine, Session


conftest.open_test_database = open_test_database
