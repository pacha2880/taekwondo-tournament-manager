import datetime
import json
import re
import sqlite3
import httpx
from sqlalchemy.dialects import registry
from sqlalchemy.dialects.sqlite.pysqlite import SQLiteDialect_pysqlite


class Cursor:
    arraysize = 1
    lists_over_the_limit = 0

    def __init__(self, connection):
        self.connection, self.rows, self.description, self.rowcount, self.lastrowid = connection, [], None, -1, None

    def execute(self, sql, params=()):
        word = sql.split()[0].upper()
        if word in ("SAVEPOINT", "RELEASE", "ROLLBACK"):
            self.connection.savepoint(word)
            return self
        if word in ("INSERT", "UPDATE", "DELETE"):
            self.connection.begin()
        params = list(params)
        if len(params) > 100:
            Cursor.lists_over_the_limit += 1
            ids, params = iter(params), []
            sql = re.sub(r"\?", lambda _: str(value) if type(value := next(ids)) is int else params.append(value) or "?", sql)
        [found] = self.connection.send([{"sql": sql, "params": params}])
        self.take(found)
        return self

    def executemany(self, sql, many):
        self.connection.begin()
        changed = 0
        for found in self.connection.send([{"sql": sql, "params": list(params)} for params in many]):
            self.take(found)
            changed += found["changes"]
        self.rowcount = changed
        return self

    def take(self, found):
        self.rows = [tuple(row) for row in found["rows"]]
        self.description = [(name, None, None, None, None, None, None) for name in found["columns"]] or None
        self.rowcount = found["changes"]
        self.lastrowid = found["last"]

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchmany(self, size=None):
        taken, self.rows = self.rows[:size or 1], self.rows[size or 1:]
        return taken

    def fetchall(self):
        taken, self.rows = self.rows, []
        return taken

    def close(self):
        self.rows = []


class Connection:
    isolation_level = None

    def __init__(self, url, base):
        self.http = httpx.Client(base_url=url, headers={"x-test-base": base}, timeout=30)
        self.depth = 0

    def begin(self):
        if not self.depth:
            self.http.post("/mark/0").raise_for_status()
            self.depth = 1

    def savepoint(self, word):
        self.begin()
        if word == "SAVEPOINT":
            self.http.post(f"/mark/{self.depth}").raise_for_status()
            self.depth += 1
        else:
            if word == "ROLLBACK":
                self.http.post(f"/restore/{self.depth - 1}").raise_for_status()
            self.depth -= 1

    def send(self, statements):
        answer = self.http.post("/", content=json.dumps(statements))
        if answer.status_code == 200:
            return answer.json()
        raise (sqlite3.IntegrityError if "SQLITE_CONSTRAINT" in answer.text else sqlite3.OperationalError)(answer.text)

    def cursor(self):
        return Cursor(self)

    def execute(self, *a):
        return self.cursor().execute(*a)

    def create_function(self, *a, **k): pass
    def commit(self):
        self.depth = 0

    def rollback(self):
        if self.depth:
            self.http.post("/restore/0").raise_for_status()
        self.depth = 0

    def close(self):
        self.http.close()


class Driver:
    paramstyle, threadsafety, apilevel = "qmark", 1, "2.0"
    sqlite_version_info, sqlite_version = (3, 45, 0), "3.45.0"

    def __getattr__(self, name):
        return getattr(sqlite3, name)

    def connect(self, url, base):
        return Connection(url, base)


class RemoteDialect(SQLiteDialect_pysqlite):
    supports_statement_cache = True
    insertmanyvalues_max_parameters = 99

    @classmethod
    def import_dbapi(cls):
        return Driver()

    def create_connect_args(self, url):
        return ([f"http://{url.host}:{url.port}", url.database], {})

    def on_connect(self):
        return None

    def get_isolation_level(self, connection):
        return "SERIALIZABLE"

    def set_isolation_level(self, connection, level): pass


registry.register("sqlite.objeto", "remota", "RemoteDialect")
