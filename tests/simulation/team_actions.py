"""Usuarios del equipo al azar (0.12.0): el simulador crea usuarios con roles, los edita, los desactiva y se loguea.

No importa `app`. Invariantes (códigos `U1`..`U5` del README):
U1 ninguna respuesta lleva una contraseña ni un hash; U2 el login devuelve exactamente los roles asignados (en la
respuesta y en el token); U3 un login equivocado da siempre el mismo 401, exista o no el usuario o esté desactivado;
U4 los roles y `is_active` valen en el siguiente request, con el token de antes; U5 nunca hay un 5xx.
"""

import random

import jwt

ALL_ROLES = ["admin", "control_table", "inspector", "weigh_in", "awards"]
WRONG_LOGIN = "Usuario o contraseña incorrectos"


class TeamSimulation:
    def __init__(self, seed: int, client, anon_client):
        self.rng = random.Random(f"team-{seed}")
        self.admin = client
        self.anon = anon_client
        self.users: dict[str, dict] = {}  # username → {id, password, roles, active, token}
        self.passwords: set[str] = set()

    def request(self, client, method: str, path: str, expected: int, **kwargs):
        resp = client.request(method, f"/api/v1{path}", **kwargs)
        assert resp.status_code < 500, f"U5: {method} {path} → {resp.status_code}"
        assert resp.status_code == expected, f"{method} {path} → {resp.status_code} (esperado {expected}): {resp.text[:200]}"
        body = resp.text
        assert "argon2" not in body, f"U1: {method} {path} devolvió un hash"
        for password in self.passwords:
            assert password not in body, f"U1: {method} {path} devolvió una contraseña"
        return resp.json() if resp.content else None

    def login(self, username: str, password: str, expected: int = 200):
        resp = self.anon.post("/api/v1/auth/login", data={"username": username, "password": password})
        assert resp.status_code == expected, f"login de {username} → {resp.status_code} (esperado {expected})"
        if expected == 401:
            assert resp.json()["detail"] == WRONG_LOGIN, f"U3: el 401 de {username} revela algo: {resp.json()['detail']}"
            return None
        return resp.json()

    def create_user(self, index: int) -> None:
        username = f"equipo{index}"
        password = f"clave-{self.rng.randrange(10**8)}-{index}"
        roles = self.rng.sample(ALL_ROLES, self.rng.randint(1, len(ALL_ROLES)))
        self.passwords.add(password)
        body = self.request(self.admin, "POST", "/team-users", 201, json={"username": username, "password": password, "roles": roles})
        assert body["username"] == username and body["is_active"] is True and sorted(body["roles"]) == sorted(roles), f"U2: {body}"
        self.users[username] = {"id": body["id"], "password": password, "roles": set(roles), "active": True, "token": None}

    def check_login(self, username: str) -> None:
        user = self.users[username]
        if not user["active"]:
            self.login(username, user["password"], expected=401)
            return
        body = self.login(username, user["password"])
        claims = jwt.decode(body["access_token"], options={"verify_signature": False})
        assert set(body["roles"]) == user["roles"] and len(body["roles"]) == len(user["roles"]), f"U2: login de {username}: {body['roles']} ≠ {user['roles']}"
        assert set(claims["roles"]) == user["roles"], f"U2: el token de {username} trae {claims['roles']} ≠ {user['roles']}"
        user["token"] = body["access_token"]

    def check_me(self, username: str) -> None:
        """U4: con el token de un login anterior, `/auth/me` ya refleja los roles y la desactivación de ahora."""
        user = self.users[username]
        if user["token"] is None:
            return
        headers = {"Authorization": f"Bearer {user['token']}"}
        if not user["active"]:
            self.request(self.anon, "GET", "/auth/me", 401, headers=headers)
            return
        me = self.request(self.anon, "GET", "/auth/me", 200, headers=headers)
        assert me["username"] == username and set(me["roles"]) == user["roles"], f"U4: /auth/me de {username}: {me}"

    def edit_user(self, username: str) -> None:
        user = self.users[username]
        change = self.rng.choice(["roles", "password", "active", "nothing"])
        payload: dict = {}
        if change == "roles":
            payload["roles"] = self.rng.sample(ALL_ROLES, self.rng.randint(1, len(ALL_ROLES)))
            user["roles"] = set(payload["roles"])
        elif change == "password":
            payload["password"] = f"nueva-{self.rng.randrange(10**8)}"
            self.passwords.add(payload["password"])
            user["password"] = payload["password"]
        elif change == "active":
            payload["is_active"] = not user["active"]
            user["active"] = payload["is_active"]
        body = self.request(self.admin, "PATCH", f"/team-users/{user['id']}", 200, json=payload)
        assert sorted(body["roles"]) == sorted(user["roles"]) and body["is_active"] is user["active"], f"U4: PATCH de {username}: {body}"

    def run(self) -> None:
        count = self.rng.randint(2, 6)
        for index in range(count):
            self.create_user(index)
        first = next(iter(self.users))
        self.request(self.admin, "POST", "/team-users", 409, json={"username": first, "password": "otra-clave-larga", "roles": ["awards"]})
        for username in self.users:
            self.check_login(username)
        self.login("nadie", "clave-inexistente", expected=401)
        self.login(first, "clave-equivocada", expected=401)
        for _ in range(self.rng.randint(4, 12)):
            username = self.rng.choice(sorted(self.users))
            self.edit_user(username)
            for other in self.users:
                self.check_me(other)
            self.check_login(username)
        listed = self.request(self.admin, "GET", "/team-users", 200)
        assert {u["username"] for u in listed} == set(self.users), "la lista no trae a todos los usuarios"
