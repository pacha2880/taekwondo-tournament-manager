"""Permisos por rol al azar (0.12.0): sobre un torneo chico, cada acción la hace un usuario al azar (sin token, un rol,
dos roles, admin del equipo o admin del `.env`) contra un endpoint al azar, en cada etapa del torneo.

No importa `app`: el oráculo es `tests/permissions.py`, la tabla del backlog. Invariantes (códigos `G1`..`G3` del README):
G1 una acción permitida al rol nunca da 401 ni 403; G2 una no permitida siempre da 403 (401 sin token); G3 nunca un 5xx;
G4 una lectura pública responde lo mismo (código y cuerpo) con el token de un rol que no es admin que sin token (una lectura pública puede
dar 403 por una regla de negocio, como la lista de inscritos antes del pesaje, pero igual para todos).
"""

import random

from tests.permissions import ADMIN, ANYONE, PERMISSIONS, TEAM_ROLES, can

LIFECYCLE_ACTIONS = ("open-registration", "close-registration", "start", "finish")
# El stream no termina nunca; el login y las acciones de ciclo de vida las maneja la simulación misma.
NOT_RANDOM = {("GET", "/api/v1/tournaments/{tournament_id}/live/stream"), ("POST", "/api/v1/auth/login")}
ACTIONS_PER_STAGE = 25
UNKNOWN_ID = 999_999


class RoleSimulation:
    def __init__(self, seed: int, client, anon_client):
        self.rng = random.Random(f"roles-{seed}")
        self.admin = client
        self.anon = anon_client
        self.viewers: list[tuple[frozenset[str] | None, dict]] = [(None, {})]  # (roles, headers)
        self.ids: dict[str, list[int]] = {}
        self.actions = sorted(set(PERMISSIONS) - NOT_RANDOM - {("POST", f"/api/v1/tournaments/{{tournament_id}}/{a}") for a in LIFECYCLE_ACTIONS})
        self.checked = 0

    def api(self, method: str, path: str, expected: int, **kwargs):
        resp = self.admin.request(method, f"/api/v1{path}", **kwargs)
        assert resp.status_code == expected, f"{method} {path} → {resp.status_code} (esperado {expected}): {resp.text[:200]}"
        return resp.json() if resp.content else None

    def login(self, username: str, password: str) -> dict:
        resp = self.anon.post("/api/v1/auth/login", data={"username": username, "password": password})
        assert resp.status_code == 200, f"login de {username} → {resp.status_code}"
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    def create_viewers(self) -> None:
        role_sets = [{role} for role in (*TEAM_ROLES, ADMIN)]
        for _ in range(3):
            role_sets.append(set(self.rng.sample([*TEAM_ROLES, ADMIN], self.rng.randint(2, 3))))
        for index, roles in enumerate(role_sets):
            username, password = f"rol{index}", f"clave-{self.rng.randrange(10**8)}"
            self.api("POST", "/team-users", 201, json={"username": username, "password": password, "roles": sorted(roles)})
            self.viewers.append((frozenset(roles), self.login(username, password)))
        self.viewers.append((frozenset({ADMIN}), dict(self.admin.headers)))  # el admin del `.env`

    def create_scene(self) -> None:
        club = self.api("POST", "/clubs", 201, json={"name": "Dojang Roles"})
        tournament = self.api("POST", "/tournaments", 201, json={"name": "Copa Roles", "date": "2026-11-15", "location": "San Salvador"})
        self.tournament_url = f"/tournaments/{tournament['id']}"
        self.advance("open-registration", deadline=True)
        categories = self.api("GET", f"/categories?tournament_id={tournament['id']}", 200)
        category = next(c for c in categories if c["name"] == "Principiantes · Cadete · Masculino · 37.1–41 kg")
        athletes, registrations = [], []
        for index in range(4):
            athlete = self.api("POST", "/athletes", 201, json={
                "name": f"Atleta {index}", "ci": str(7000000 + index), "birth_date": "2012-01-01", "gender": "male",
                "grade": "kup_6", "weight_kg": 40, "club_id": club["id"],
            })
            registrations.append(self.api("POST", "/registrations", 201, json={"athlete_id": athlete["id"], "category_id": category["id"]}))
            athletes.append(athlete)
        self.ids = {
            "tournament_id": [tournament["id"]], "club_id": [club["id"]], "category_id": [category["id"]],
            "athlete_id": [a["id"] for a in athletes], "registration_id": [r["id"] for r in registrations],
            "match_id": [], "area_id": [], "bracket_id": [], "user_id": [1, 2], "account_id": [1, 2],
        }

    def advance(self, action: str, deadline: bool = False) -> None:
        if deadline:
            self.api("PATCH", self.tournament_url, 200, json={"registration_deadline": "2026-06-01T00:00:00+00:00"})
        if action == "start":
            for registration_id in self.ids["registration_id"]:
                self.admin.post(f"/api/v1/registrations/{registration_id}/weigh-in", json={"weight_kg": 40})
        self.api("POST", f"{self.tournament_url}/{action}", 200)

    def body_for(self, method: str, path: str):
        athlete = self.rng.choice(self.ids["athlete_id"])
        if path.endswith("/rounds"):
            return {"round_number": self.rng.randint(1, 2), "red_points": self.rng.randint(0, 9), "blue_points": self.rng.randint(0, 9)}
        if path.endswith("/forfeit") and method == "POST":
            return {"athlete_id": athlete, "win_method": self.rng.choice(["withdrawal", "disqualification"])}
        if path.endswith("/weigh-in") and method == "POST":
            return {"weight_kg": self.rng.choice([40, 45])}
        if path.endswith("/inspection"):
            return {"red_inspected": self.rng.random() < 0.5, "blue_inspected": self.rng.random() < 0.5}
        if path.endswith("/corrections") and method == "POST":
            return {"round_scores": [{"red_points": 5, "blue_points": 3}]}
        return {}

    def one_action(self) -> None:
        method, template = self.rng.choice(self.actions)
        roles, headers = self.rng.choice(self.viewers)
        path = template.format_map({key: self.rng.choice(ids + [UNKNOWN_ID]) if ids else UNKNOWN_ID for key, ids in self.ids.items()})
        json = self.body_for(method, template) if method in ("POST", "PUT", "PATCH") else None
        resp = self.anon.request(method, path, headers=headers, json=json)
        who = "sin token" if roles is None else "+".join(sorted(roles))
        what = f"{method} {template} ({who}) → {resp.status_code}"
        assert resp.status_code < 500, f"G3: {what}: {resp.text[:200]}"
        permission = PERMISSIONS[(method, template)]
        if permission == ANYONE:
            assert resp.status_code != 401, f"G1: pública y pide token: {what}"
            if method == "GET" and roles is not None and ADMIN not in roles:
                anonymous = self.anon.get(path)
                assert (anonymous.status_code, anonymous.json()) == (resp.status_code, resp.json()), f"G4: {what} pero sin token da {anonymous.status_code} o un cuerpo distinto"
        elif can(roles, permission):
            assert resp.status_code not in (401, 403), f"G1: permitida y rechazada: {what}"
        else:
            assert resp.status_code == (401 if roles is None else 403), f"G2: no permitida y no rechazada: {what}"
        self.checked += 1

    def refresh_matches(self) -> None:
        bracket = self.admin.get(f"/api/v1/categories/{self.ids['category_id'][0]}/bracket")
        if bracket.status_code == 200:
            self.ids["match_id"] = [m["id"] for m in bracket.json()["matches"]]

    def run(self) -> None:
        self.create_viewers()
        self.create_scene()
        for action in ("close-registration", "start"):
            for _ in range(ACTIONS_PER_STAGE):
                self.one_action()
            self.advance(action)
            self.refresh_matches()
        for _ in range(ACTIONS_PER_STAGE):
            self.one_action()
        assert self.checked == 3 * ACTIONS_PER_STAGE
