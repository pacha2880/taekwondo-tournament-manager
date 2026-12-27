import os
import remota
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker
from app.database import get_db, get_session_factory
from externo import app, inner

Session = sessionmaker(autocommit=False, autoflush=False, bind=sa.create_engine(f"sqlite+objeto://{os.environ['OBJETO']}"))


def session():
    db = Session()
    try:
        yield db
    finally:
        db.close()


inner.dependency_overrides[get_db] = session
inner.dependency_overrides[get_session_factory] = lambda: Session
