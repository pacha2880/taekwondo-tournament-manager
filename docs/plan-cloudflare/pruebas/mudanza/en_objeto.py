import os
import httpx, sqlalchemy as sa, remota
from sqlalchemy.orm import sessionmaker
from app.database import get_db, get_session_factory
from app.main import app
from tests import conftest
URL, BASE = os.environ["OBJETO_URL"], f"p{os.getpid()}"
http = httpx.Client(base_url=URL, headers={"x-test-base": BASE})
engine = sa.create_engine(f"sqlite+objeto://{URL.split('//')[1]}/{BASE}")
Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
def open_test_database():
    http.post("/wipe").raise_for_status()
    def override_get_db():
        db = Session()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = lambda: Session
    return engine, Session
conftest.open_test_database = open_test_database
