"""Doble de Firebase para los tests: firma ID tokens locales (RS256) con los claims que emite Firebase Auth y entrega
su clave pública, para pasarla como `signing_key` a `app.services.firebase_auth.verify_id_token`."""

import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.services.firebase_auth import ISSUER_PREFIX

PROJECT_ID = "torneos-test"


class FirebaseDouble:
    def __init__(self, project_id: str = PROJECT_ID, kid: str = "clave-de-prueba"):
        self.project_id = project_id
        self.kid = kid
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def signing_key(self, kid: str):
        if kid != self.kid:
            raise KeyError(kid)
        return self._private_key.public_key()

    def id_token(
        self,
        uid: str = "uid-1",
        email: str = "ana@example.com",
        email_verified: bool = True,
        name: str | None = None,
        kid: str | None = None,
        **overrides,
    ) -> str:
        """Un ID token como el de Firebase. `overrides` cambia claims (`exp`, `aud`, `iss`…); `None` los quita. `kid`
        cambia el del encabezado (uno desconocido no tiene clave)."""
        now = int(time.time())
        claims = {
            "iss": ISSUER_PREFIX + self.project_id,
            "aud": self.project_id,
            "auth_time": now,
            "user_id": uid,
            "sub": uid,
            "iat": now,
            "exp": now + 3600,
            "email": email,
            "email_verified": email_verified,
            "firebase": {"identities": {"email": [email]}, "sign_in_provider": "password"},
        }
        if name is not None:
            claims["name"] = name
        claims.update(overrides)
        claims = {key: value for key, value in claims.items() if value is not None}
        return jwt.encode(claims, self._private_key, algorithm="RS256", headers={"kid": kid or self.kid})
