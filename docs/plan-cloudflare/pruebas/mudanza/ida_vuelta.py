import json, os, pathlib, pytest, sqlalchemy as sa
import pasa
from tests import conftest
vuelta = sa.create_engine(os.environ["VUELTA_URL"])
total = {"pruebas": 0, "filas": 0, "distintas": 0, "tablas": {}}
original = conftest.close_test_database
def close(engine):
    path = f"/tmp/iv{os.getpid()}.sqlite"; pathlib.Path(path).unlink(missing_ok=True)
    rows = pasa.to_sqlite(engine, path); pasa.Base.metadata.create_all(vuelta); pasa.to_postgres(path, vuelta)
    a, b = pasa.dump(engine), pasa.dump(vuelta)
    total["pruebas"] += 1; total["filas"] += rows
    for t in a:
        if t != "secuencias": total["tablas"][t] = total["tablas"].get(t, 0) + len(a[t])
        if a[t] != b[t]:
            total["distintas"] += 1; total.setdefault("casos", []).append([t, next(([str(x), str(y)] for x, y in zip(a[t], b[t]) if x != y), "largo")])
    original(engine)
conftest.close_test_database = close
def pytest_sessionfinish(session):
    pathlib.Path(os.environ["SALIDA"]).write_text(json.dumps(total, ensure_ascii=False, indent=1))
