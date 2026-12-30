import base64
import json
import os
import time
import types

import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from jwt.algorithms import RSAAlgorithm

from app.services import firebase_auth

FIREBASE_PROJECT = "torneos-inventados"
FAMILY_USER = "family:"
USUAL_KEY = "clave-1"
BROKEN_KEY = {"kid": "clave-rota", "kty": "RSA"}
FAILURES = {
    "fails": lambda: httpx.Response(500, json={"keys": [public_key(USUAL_KEY)]}),
    "redirects": lambda: httpx.Response(302, headers={"Location": "https://otra.example/"}),
    "not_json": lambda: httpx.Response(200, text="<html>no son claves</html>"),
    "without_keys": lambda: httpx.Response(200, json={"keys": []}),
    "broken_key": lambda: httpx.Response(200, json={"keys": [BROKEN_KEY]}),
    "one_broken_key": lambda: httpx.Response(200, json={"keys": [public_key(USUAL_KEY), BROKEN_KEY]}),
}

private_keys = {}


def private_key(name):
    if name not in private_keys:
        private_keys[name] = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_keys[name]


def public_key(name):
    return RSAAlgorithm.to_jwk(private_key(name).public_key(), as_dict=True) | {"kid": name, "alg": "RS256", "use": "sig"}


def encoded(content):
    return base64.urlsafe_b64encode(content if isinstance(content, bytes) else json.dumps(content).encode()).decode().rstrip("=")


def id_token(user, claims=None, kid=USUAL_KEY, signedWith=None, tamperedWith=None):
    now = int(time.time())
    usual = {
        "iss": f"https://securetoken.google.com/{FIREBASE_PROJECT}", "aud": FIREBASE_PROJECT, "auth_time": now, "user_id": f"uid-{user}", "sub": f"uid-{user}", "iat": now, "exp": now + 3600,
        "email": f"{user}@correo.example", "email_verified": True, "firebase": {"identities": {"email": [f"{user}@correo.example"]}, "sign_in_provider": "password"},
    }
    sent = {name: now + value["secondsFromNow"] if isinstance(value, dict) and "secondsFromNow" in value else value for name, value in (usual | (claims or {})).items() if value is not None}
    header = encoded({"alg": "RS256", "typ": "JWT"} | ({} if kid is None else {"kid": kid}))
    key = private_key(signedWith or (kid if isinstance(kid, str) else USUAL_KEY))
    signature = key.sign(f"{header}.{encoded(sent)}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{encoded(sent | (tamperedWith or {}))}.{encoded(signature)}"


class Google:
    def __init__(self, read_clock):
        self.expect()
        firebase_auth._now = lambda: read_clock().timestamp()
        firebase_auth.httpx = types.SimpleNamespace(get=self.get, Timeout=httpx.Timeout, HTTPError=httpx.HTTPError)

    def expect(self, answers=(), without_project=False):
        self.answers = list(answers)
        self.downloads = 0
        firebase_auth._keys, firebase_auth._fetched_at, firebase_auth._last_attempt, firebase_auth._last_attempt_failed = {}, None, None, False
        if without_project:
            os.environ.pop("FIREBASE_PROJECT_ID", None)
        else:
            os.environ["FIREBASE_PROJECT_ID"] = FIREBASE_PROJECT

    def get(self, url, **options):
        assert url == firebase_auth.GOOGLE_JWKS_URL
        self.downloads += 1
        answer = self.answers.pop(0) if self.answers else [USUAL_KEY]
        if answer == "unreachable":
            raise httpx.ConnectError("sin red")
        if answer == "slow":
            raise httpx.ReadTimeout("no contesta")
        response = FAILURES[answer]() if isinstance(answer, str) else httpx.Response(200, json={"keys": [public_key(kid) for kid in answer]})
        response.request = httpx.Request("GET", url)
        return response
