import os, sqlite3, sys, time, pathlib, httpx, sqlalchemy as sa
import pasa
from esquema import statements
U = "postgresql+psycopg://taekwondo:taekwondo@127.0.0.1:5433/"
ida, vuelta = sa.create_engine(U + "mudanza_test"), pasa.writable_though_closed("postgresql+psycopg://duenio:x@127.0.0.1:5433/regreso_test")
one, two = "/tmp/ida.sqlite", "/tmp/vuelta.sqlite"
[pathlib.Path(p).unlink(missing_ok=True) for p in (one, two)]
http = httpx.Client(base_url="http://127.0.0.1:9700", headers={"x-test-base": "mudanza"}, timeout=60)
http.post("/wipe").raise_for_status()
t = [time.perf_counter()]; lap = lambda name: (t.append(time.perf_counter()), print(f"{name}: {t[-1] - t[-2]:.2f} s"))
print(pasa.to_sqlite(ida, one), "filas", pathlib.Path(one).stat().st_size // 1024, "KB"); lap("postgres a sqlite")
lite = sqlite3.connect(one); names = [t.name for t in pasa.TABLES] + ["sqlite_sequence"]
send = [{"sql": "pragma defer_foreign_keys = on"}, {"sql": "delete from sqlite_sequence"}]
for name in names:
    for row in lite.execute(f"select * from {name}"): send.append({"sql": f"insert into {name} values ({','.join('?' * len(row))})", "params": row})
http.post("/", json=send).raise_for_status(); lap("sqlite al objeto, una transacción")
found = http.post("/", json=[{"sql": f"select * from {n}"} for n in names]).json(); lap("volcar el objeto")
back = sqlite3.connect(two)
for s in statements(): back.execute(s)
back.execute("delete from sqlite_sequence")
for name, got in zip(names, found): back.executemany(f"insert into {name} values ({','.join('?' * len(got['columns']))})", got["rows"])
back.commit(); print(pasa.to_postgres(two, vuelta), "filas"); lap("sqlite a postgres")
a, b = pasa.dump(ida), pasa.dump(vuelta); print("tablas distintas:", [k for k in a if a[k] != b[k]], "de", len(a))
