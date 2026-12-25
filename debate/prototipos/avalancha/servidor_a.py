import argparse
import importlib.util
import os
import sys
from pathlib import Path

import sqlalchemy

ROOT = Path('/home/claude/taekwondo-tournament-manager')
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CLOSING_EMAILS_WATCHER", "off")
os.environ.setdefault("SECRET_KEY", "medida-local-solo-para-la-prueba-0123456789")

parser = argparse.ArgumentParser()
parser.add_argument("--puerto", type=int, required=True)
parser.add_argument("--conexiones", type=int, default=None)
parser.add_argument("--hilos", type=int, default=None)
parser.add_argument("--pedidos-a-la-vez", type=int, default=None)
parser.add_argument("--fila-aparte-para-la-mesa", action="store_true")
parser.add_argument("--con-resumen", action="store_true")
parser.add_argument("--foto", action="store_true")
args = parser.parse_args()

if args.conexiones:
    original = sqlalchemy.create_engine
    sqlalchemy.create_engine = lambda url, **kwargs: original(url, **{**kwargs, "pool_size": args.conexiones, "max_overflow": 0})

import asyncio  # noqa: E402

import anyio.to_thread  # noqa: E402
import uvicorn  # noqa: E402

from app.main import app  # noqa: E402

if args.con_resumen:
    prototype = importlib.util.spec_from_file_location("prototipo", ROOT / "debate" / "prototipos" / "python_afinado" / "servidor.py")
    prototype.loader.exec_module(importlib.util.module_from_spec(prototype))

if args.foto:
    sys.path.insert(0, "/tmp/c-2r")
    import foto as F
    @app.get("/stats")
    def stats():
        return F.STATS
else:
    F = None
in_flight = asyncio.Semaphore(args.pedidos_a_la_vez or 10_000)


async def limited(scope, receive, send):
    if args.hilos:
        anyio.to_thread.current_default_thread_limiter().total_tokens = args.hilos
    if F and scope["type"] == "http" and await F.try_serve(scope, receive, send):
        return
    if scope["type"] != "http" or "/live" in scope["path"] or (args.fila_aparte_para_la_mesa and scope["method"] != "GET"):
        return await app(scope, receive, send)
    async with in_flight:
        await app(scope, receive, send)


uvicorn.run(limited, host="127.0.0.1", port=args.puerto, log_level="warning")
