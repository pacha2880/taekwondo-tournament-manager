import contextvars, datetime, os, json
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from argon2 import PasswordHasher
from app import clock
from app.services import team
team._hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
now = contextvars.ContextVar("now", default=None)
clock.utc_now = lambda: now.get() or datetime.datetime.now(datetime.timezone.utc)
from app.main import app as inner
from app.services.firebase_auth import get_signing_key
def key(kid):
    if kid != "clave-de-prueba": raise KeyError(kid)
    return load_pem_public_key(open(os.environ["DOUBLE_KEY"],"rb").read())
inner.dependency_overrides[get_signing_key] = lambda: key
async def app(scope, receive, send):
    if scope["type"] == "http":
        for k, v in scope["headers"]:
            if k == b"x-test-now": now.set(datetime.datetime.fromisoformat(v.decode()))
    await inner(scope, receive, send)
