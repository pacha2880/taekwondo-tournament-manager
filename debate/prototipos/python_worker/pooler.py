import sys, time, psycopg, threading
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
def run(name, port, **ca):
    e = create_engine(f"postgresql+psycopg://taekwondo:taekwondo@127.0.0.1:{port}/tkd_p", pool_size=5, connect_args=ca)
    bad = 0; first = None; lock = threading.Lock()
    def w(k):
        nonlocal bad, first
        for i in range(60):
            try:
                with e.connect() as c, c.begin():
                    c.execute(text("select id from tournaments where id=:i for update"), {"i": (i + k) % 5 + 1}).all()
                    c.execute(text("select count(*) from matches where id > :i"), {"i": i}).all()
            except Exception as x:
                with lock:
                    bad += 1; first = first or str(x).splitlines()[0]
    ts = [threading.Thread(target=w, args=(k,)) for k in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    print(f"{name}: {bad} de 480 fallan", first or "", flush=True)
for _ in range(2):
    run("directa", 5433); run("sesion", 9590); run("transaccion, psycopg de fabrica", 9591); run("transaccion, prepare_threshold=None", 9591, prepare_threshold=None)
