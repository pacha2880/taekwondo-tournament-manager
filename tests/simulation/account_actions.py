"""Cuentas al azar (0.13.0): varias cuentas de Firebase (el doble de `tests/firebase_double.py`) cargan atletas, los
editan, los inscriben, los retiran y husmean en lo de las otras, contra un torneo con inscripciones abiertas.

No importa `app`: el oráculo es `tests/simulation/invariants.py` (la categoría donde encaja un atleta, calculada desde la
estructura del torneo) y lo escrito en el backlog. Invariantes (códigos `N1`..`N6` del README):
N1 una cuenta nunca ve ni toca un atleta o una inscripción de otra ni de nadie (siempre `404`, y sus listas traen
exactamente lo suyo); N2 ninguna respuesta a una cuenta trae el nombre ni el CI de un atleta ajeno (la fecha de nacimiento y
el peso van en el mismo objeto que el nombre, así que quedan cubiertos); N3 inscribir da `201` solo en la categoría donde
encaja (`422` en otra, `409` si ya está inscrito) y las categorías elegibles son esa sola; N4 nunca un 5xx y todo error
trae un `detail` de texto; N5 un CI repetido es `409` y no crea nada, `similar_athlete_ids` es exactamente lo parecido
(mismo nombre normalizado y fecha, y no si los dos tienen CI); N6 una edición que saca al atleta de su categoría pide
confirmar el retiro, y al final el admin ve las mismas inscripciones que el modelo, hechas por la cuenta dueña.
"""

import random
import unicodedata

from tests.simulation import invariants as inv

TOURNAMENT_DATE = "2026-11-15"
TOURNAMENT_YEAR = 2026
ACCOUNTS = 3
STEPS = 60
CI_TAKEN = "Ya existe un atleta con ese CI. Pídele al organizador que lo vincule a tu cuenta"
NOT_FOUND = "Atleta no encontrado"
FIRST_NAMES = ["José", "Ángela", "María", "Íñigo", "Lucía", "Mateo", "Ñusta", "Álvaro"]
LAST_NAMES = ["Pérez", "Quispe", "Mamani", "Gómez", "Ríos", "Fernández"]


def json_strings(value):
    """Todos los textos de un JSON, para comparar valores exactos (un nombre ajeno puede ser prefijo de uno propio)."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from json_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from json_strings(item)


def fold(name: str) -> str:
    without_accents = "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))
    return " ".join(without_accents.casefold().split())


class AccountSimulation:
    def __init__(self, seed: int, client, anon_client, firebase):
        self.rng = random.Random(f"accounts-{seed}")
        self.admin, self.anon, self.firebase = client, anon_client, firebase
        self.accounts: list[dict] = []  # uid, headers, id, registrations {id: athlete_id}, active
        self.athletes: dict[int, dict] = {}  # id → datos del atleta + `owner` (índice de cuenta o None)
        self.next_athlete = 0
        self.checked = 0

    # --- Pedidos

    def request(self, client, method: str, path: str, expected: int, headers=None, who: int | None = None, **kwargs):
        resp = client.request(method, f"/api/v1{path}", headers=headers, **kwargs)
        what = f"{method} {path} (cuenta {who}) → {resp.status_code}"
        assert resp.status_code < 500, f"N4: {what}: {resp.text[:200]}"
        assert resp.status_code == expected, f"{what} (esperado {expected}): {resp.text[:300]}"
        if resp.status_code >= 400:
            assert isinstance(resp.json().get("detail"), str), f"N4: {what} sin `detail` de texto"
        if who is not None and resp.content:
            strings = set(json_strings(resp.json()))
            for athlete in self.athletes.values():
                if athlete["owner"] != who:
                    assert athlete["name"] not in strings, f"N2: {what} trae el nombre de un atleta ajeno ({athlete['name']!r})"
                    assert athlete["ci"] is None or athlete["ci"] not in strings, f"N2: {what} trae el CI de un atleta ajeno ({athlete['ci']})"
        self.checked += 1
        return resp.json() if resp.content else None

    def act(self, who: int, method: str, path: str, expected: int, **kwargs):
        account = self.accounts[who]
        return self.request(self.anon, method, f"/account{path}", expected, headers=account["headers"], who=who, **kwargs)

    # --- Escena

    def setup(self) -> None:
        clubs = [self.request(self.admin, "POST", "/clubs", 201, json={"name": f"Dojang {i}"}) for i in range(3)]
        self.club_ids = [c["id"] for c in clubs]
        tournament = self.request(self.admin, "POST", "/tournaments", 201, json={"name": "Copa Cuentas", "date": TOURNAMENT_DATE, "location": "San Salvador"})
        self.tournament_id = tournament["id"]
        url = f"/tournaments/{self.tournament_id}"
        self.request(self.admin, "PATCH", url, 200, json={"registration_deadline": "2026-06-01T00:00:00+00:00"})
        self.request(self.admin, "POST", f"{url}/open-registration", 200)
        self.structure = self.request(self.admin, "GET", f"{url}/category-structure", 200)
        self.categories = self.request(self.admin, "GET", f"/categories?tournament_id={self.tournament_id}", 200)
        for index in range(ACCOUNTS):
            uid = f"uid-sim-{index}"
            headers = {"Authorization": f"Bearer {self.firebase.id_token(uid=uid, email=f'cuenta{index}@example.com', name=f'Cuenta {index}')}"}
            self.accounts.append({"uid": uid, "headers": headers, "registrations": {}})
            body = self.request(self.anon, "GET", "/account", 200, headers=headers)
            self.accounts[index]["id"] = body["id"]
            assert body["is_active"] is True and body["email"] == f"cuenta{index}@example.com", f"N1: {body}"
        for _ in range(2):  # atletas del organizador, sin cuenta, ya inscritos: ninguna cuenta debe verlos
            athlete = self.new_athlete_body()
            created = self.request(self.admin, "POST", "/athletes", 201, json=athlete)
            self.athletes[created["id"]] = {**athlete, "id": created["id"], "owner": None}
            category = self.expected_category(self.athletes[created["id"]])
            self.request(self.admin, "POST", "/registrations", 201, json={"athlete_id": created["id"], "category_id": category["id"]})

    # --- Modelo

    def new_athlete_body(self, **overrides) -> dict:
        self.next_athlete += 1
        year = self.rng.randint(2000, 2021)
        body = {
            "name": f"{self.rng.choice(FIRST_NAMES)} {self.rng.choice(LAST_NAMES)} {self.next_athlete:03d}",
            "ci": str(8_000_000 + self.next_athlete) if self.rng.random() < 0.6 else None,
            "birth_date": f"{year}-{self.rng.randint(1, 12):02d}-{self.rng.randint(1, 28):02d}",
            "gender": self.rng.choice(["male", "female"]),
            "grade": self.rng.choice(inv.GRADES),
            "weight_kg": round(self.rng.uniform(18, 95), 1),
            "club_id": self.rng.choice(self.club_ids),
        }
        return {**body, **overrides}

    def expected_category(self, athlete: dict) -> dict:
        return inv.expected_category(athlete, self.structure, self.categories, TOURNAMENT_YEAR)

    def similar_to(self, athlete: dict, own_id: int | None = None) -> list[int]:
        """N5: mismo nombre normalizado y misma fecha de nacimiento; si los dos tienen CI, no."""
        return sorted(
            other["id"]
            for other in self.athletes.values()
            if other["id"] != own_id
            and fold(other["name"]) == fold(athlete["name"])
            and other["birth_date"] == athlete["birth_date"]
            and not (other["ci"] and athlete["ci"])
        )

    def mine(self, who: int) -> list[dict]:
        return [a for a in self.athletes.values() if a["owner"] == who]

    def registered_category(self, who: int, athlete_id: int) -> int | None:
        for registration_id, (owned_athlete, category_id) in self.accounts[who]["registrations"].items():
            if owned_athlete == athlete_id:
                return category_id
        return None

    # --- Acciones

    def create_athlete(self, who: int) -> None:
        roll = self.rng.random()
        if roll < 0.12 and any(a["ci"] for a in self.athletes.values()):
            taken = self.rng.choice([a for a in self.athletes.values() if a["ci"]])
            before = len(self.act(who, "GET", "/athletes", 200))
            self.act(who, "POST", "/athletes", 409, json=self.new_athlete_body(ci=taken["ci"]))  # N5
            assert len(self.act(who, "GET", "/athletes", 200)) == before, "N5: un CI repetido creó un atleta"
            return
        body = self.new_athlete_body()
        if roll > 0.8:  # un gemelo: el mismo nombre con otras mayúsculas y espacios, y la misma fecha
            twin = self.rng.choice(list(self.athletes.values()))
            body["name"] = "  " + twin.get("base", twin["name"]).upper().replace(" ", "   ") + " " * self.next_athlete  # único por el relleno
            body["birth_date"] = twin["birth_date"]
        created = self.act(who, "POST", "/athletes", 201, json=body)
        assert created["account_id"] == self.accounts[who]["id"], f"N1: el atleta nuevo quedó en la cuenta {created['account_id']}"
        athlete = {**body, "id": created["id"], "owner": who, "name": created["name"]}
        if roll > 0.8:
            athlete["base"] = twin.get("base", twin["name"])
        assert created["similar_athlete_ids"] == self.similar_to(athlete, created["id"]), f"N5: parecidos de {body['name']}: {created['similar_athlete_ids']}"
        self.athletes[created["id"]] = athlete

    def register(self, who: int) -> None:
        mine = self.mine(who)
        if not mine:
            return
        athlete = self.rng.choice(mine)
        right = self.expected_category(athlete)
        category = right if self.rng.random() < 0.7 else self.rng.choice(self.categories)
        payload = {"athlete_id": athlete["id"], "category_id": category["id"]}
        if category["id"] != right["id"]:
            self.act(who, "POST", "/registrations", 422, json=payload)  # N3: encajar se revisa antes que el duplicado
        elif self.registered_category(who, athlete["id"]) is not None:
            self.act(who, "POST", "/registrations", 409, json=payload)  # N3
        else:
            created = self.act(who, "POST", "/registrations", 201, json=payload)
            assert created["registered_by_account_id"] == self.accounts[who]["id"], f"N6: {created}"
            assert created["weigh_in_status"] == ("not_required" if category["is_festival"] else "pending"), f"N3: {created}"
            self.accounts[who]["registrations"][created["id"]] = (athlete["id"], category["id"])

    def withdraw(self, who: int) -> None:
        registrations = self.accounts[who]["registrations"]
        if not registrations:
            return
        registration_id = self.rng.choice(sorted(registrations))
        self.act(who, "DELETE", f"/registrations/{registration_id}", 204)
        del registrations[registration_id]
        self.act(who, "DELETE", f"/registrations/{registration_id}", 404)  # ya no existe

    def edit_athlete(self, who: int) -> None:
        mine = self.mine(who)
        if not mine:
            return
        athlete = self.rng.choice(mine)
        field = self.rng.choice(["name", "weight_kg", "grade", "birth_date", "club_id", "ci"])
        change = {
            "name": lambda: {"name": f"{self.rng.choice(FIRST_NAMES)} {self.rng.choice(LAST_NAMES)} {athlete['id']:03d}"},
            "weight_kg": lambda: {"weight_kg": round(self.rng.uniform(18, 95), 1)},
            "grade": lambda: {"grade": self.rng.choice(inv.GRADES)},
            "birth_date": lambda: {"birth_date": f"{self.rng.randint(2000, 2021)}-{self.rng.randint(1, 12):02d}-{self.rng.randint(1, 28):02d}"},
            "club_id": lambda: {"club_id": self.rng.choice(self.club_ids)},
            "ci": lambda: {"ci": None if self.rng.random() < 0.5 else str(8_500_000 + self.rng.randint(1, 10**5))},
        }[field]()
        taken_ci = [a["ci"] for a in self.athletes.values() if a["ci"] and a["id"] != athlete["id"]]
        if field == "ci" and taken_ci and self.rng.random() < 0.4:
            self.act(who, "PATCH", f"/athletes/{athlete['id']}", 409, json={"ci": self.rng.choice(taken_ci)})  # N5
            return
        if field == "ci" and change["ci"] and any(change["ci"] == a["ci"] for a in self.athletes.values()):
            return
        proposed = {**athlete, **change}
        registered = self.registered_category(who, athlete["id"])
        url = f"/athletes/{athlete['id']}"
        if registered is not None and self.expected_category(proposed)["id"] != registered:
            self.act(who, "PATCH", url, 409, json=change)  # N6: sin confirmar, no cambia nada
            assert self.act(who, "GET", url, 200)["weight_kg"] == athlete["weight_kg"], "N6: el 409 cambió el atleta"
            if self.rng.random() < 0.5:
                return
            saved = self.act(who, "PATCH", url, 200, json=change, params={"confirm_withdrawal": True})
            registrations = self.accounts[who]["registrations"]
            new = self.expected_category(proposed)
            for registration_id in [r for r, (a, _) in registrations.items() if a == athlete["id"]]:
                registrations[registration_id] = (athlete["id"], new["id"])  # N6: pasa sola a la categoría donde ahora encaja
            assert [m["category_id"] for m in saved["moved_registrations"]] == [new["id"]], f"N6: {saved['moved_registrations']}"
        else:
            saved = self.act(who, "PATCH", url, 200, json=change)
        if field == "name":
            proposed.pop("base", None)
        self.athletes[athlete["id"]] = athlete = {**proposed, "owner": who}
        assert saved["similar_athlete_ids"] == self.similar_to(athlete, athlete["id"]), f"N5: parecidos tras editar: {saved['similar_athlete_ids']}"

    def probe_foreign(self, who: int) -> None:
        foreign = [a for a in self.athletes.values() if a["owner"] != who]
        if foreign:
            athlete = self.rng.choice(foreign)
            url = f"/athletes/{athlete['id']}"
            self.act(who, "GET", url, 404)
            self.act(who, "PATCH", url, 404, json={"name": "Robado"})
            self.act(who, "GET", f"{url}/eligible-categories", 404, params={"tournament_id": self.tournament_id})
            self.act(who, "POST", "/registrations", 404, json={"athlete_id": athlete["id"], "category_id": self.rng.choice(self.categories)["id"]})
            assert self.athletes[athlete["id"]]["name"] == athlete["name"]
        other_registrations = [r for i, account in enumerate(self.accounts) if i != who for r in account["registrations"]]
        if other_registrations:
            self.act(who, "DELETE", f"/registrations/{self.rng.choice(other_registrations)}", 404)

    def read_everything(self, who: int) -> None:
        mine = self.mine(who)
        listed = self.act(who, "GET", "/athletes", 200)
        assert sorted(a["id"] for a in listed) == sorted(a["id"] for a in mine), f"N1: la cuenta {who} lista {[a['id'] for a in listed]}"
        assert [a["name"] for a in listed] == sorted(a["name"] for a in listed), "N1: la lista no va por nombre"
        registrations = self.act(who, "GET", "/registrations", 200)
        expected = self.accounts[who]["registrations"]
        assert [r["id"] for r in registrations] == sorted(expected), f"N1: inscripciones de la cuenta {who}: {[r['id'] for r in registrations]} ≠ {sorted(expected)}"
        for registration in registrations:
            assert registration["registered_by_account_id"] == self.accounts[who]["id"], f"N6: {registration}"
        if mine:
            athlete = self.rng.choice(mine)
            eligible = self.act(who, "GET", f"/athletes/{athlete['id']}/eligible-categories", 200, params={"tournament_id": self.tournament_id})
            assert [c["id"] for c in eligible if c["discipline"] == "sparring"] == [self.expected_category(athlete)["id"]], f"N3: elegibles de {athlete['name']}: {[c['name'] for c in eligible]}"

    def toggle_active(self, who: int) -> None:
        account = self.accounts[who]
        self.request(self.admin, "PATCH", f"/accounts/{account['id']}", 200, json={"is_active": False})
        self.request(self.anon, "GET", "/account/athletes", 401, headers=account["headers"])  # una cuenta desactivada no entra
        self.request(self.admin, "PATCH", f"/accounts/{account['id']}", 200, json={"is_active": True})

    def final_check(self) -> None:
        """N6: lo que ve el admin es lo del modelo, con la cuenta dueña de cada atleta."""
        athletes = {a["id"]: a for a in self.request(self.admin, "GET", "/athletes", 200)}
        for athlete_id, athlete in self.athletes.items():
            expected_owner = None if athlete["owner"] is None else self.accounts[athlete["owner"]]["id"]
            assert athletes[athlete_id]["account_id"] == expected_owner, f"N6: el atleta {athlete_id} tiene la cuenta {athletes[athlete_id]['account_id']}"
        by_account = {
            r["id"]: r["registered_by_account_id"]
            for r in self.request(self.admin, "GET", "/registrations", 200)
            if r["registered_by_account_id"] is not None
        }
        expected = {rid: account["id"] for account in self.accounts for rid in account["registrations"]}
        assert by_account == expected, f"N6: inscripciones por cuenta {by_account} ≠ {expected}"

    def run(self) -> None:
        self.setup()
        actions = [(self.create_athlete, 5), (self.register, 5), (self.withdraw, 2), (self.edit_athlete, 4), (self.probe_foreign, 2), (self.read_everything, 2), (self.toggle_active, 1)]
        for who in range(ACCOUNTS):  # todas arrancan con algo
            self.create_athlete(who)
        for _ in range(STEPS):
            action = self.rng.choices([a for a, _ in actions], weights=[w for _, w in actions])[0]
            action(self.rng.randrange(ACCOUNTS))
        for who in range(ACCOUNTS):
            self.read_everything(who)
        self.final_check()
