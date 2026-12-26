# copia la base de prueba a SQLite para no depender de red dentro de Pyodide
import sys; sys.path.insert(0,"/tmp/p-4/repo-w2")
import os
import sqlalchemy as sa
from app.database import Base
import app.models
src=sa.create_engine("postgresql+psycopg://taekwondo:taekwondo@localhost:5433/tkd")
if os.path.exists("d.db"): os.remove("d.db")
dst=sa.create_engine("sqlite:///d.db"); Base.metadata.create_all(dst)
with src.connect() as a, dst.begin() as b:
    a.execute(sa.text("set transaction read only"))
    n=0
    for t in Base.metadata.sorted_tables:
        rows=[dict(r._mapping) for r in a.execute(t.select())]
        if rows: b.execute(t.insert(),rows); n+=len(rows)
    print(n)
