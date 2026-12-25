import argparse
import importlib.util
import os
import sys
from pathlib import Path

import sqlalchemy

ROOT = Path("/home/claude/taekwondo-tournament-manager")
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
parser.add_argument("--avisar", default="")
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

if args.avisar:
    import queue
    import threading

    import httpx
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app import models

    pending = queue.SimpleQueue()

    @event.listens_for(Session, "before_flush")
    def remember_changed_categories(session, _context, _instances):
        seen = session.info.setdefault("cambio", {"categorias": set(), "todo": False})
        for row in [*session.new, *(r for r in session.dirty if session.is_modified(r, include_collections=False)), *session.deleted]:
            match = session.get(models.Match, row.match_id) if isinstance(row, (models.RoundScore, models.MatchCorrection)) else row
            if isinstance(match, models.Match):
                seen["categorias"].add(match.bracket.category_id)
            elif not isinstance(row, models.OutboxEmail):
                seen["todo"] = True
                if os.environ.get("VER"): print("todo por", type(row).__name__, flush=True)

    @event.listens_for(Session, "after_commit")
    def announce(session):
        if seen := session.info.pop("cambio", None):
            pending.put({"categorias": [c for c in seen["categorias"] if c], "todo": seen["todo"]})

    def deliver():
        with httpx.Client(timeout=5) as http:
            while True:
                change = pending.get()
                try:
                    http.post(args.avisar + "/_cambio", json=change, headers={"x-secreto": "local"})
                except httpx.HTTPError:
                    pass

    threading.Thread(target=deliver, daemon=True).start()

served = {"GET": 0, "POST": 0}
in_flight = asyncio.Semaphore(args.pedidos_a_la_vez or 10_000)


async def limited(scope, receive, send):
    if scope["type"] == "http" and scope["path"] == "/_cuenta":
        await send({"type": "http.response.start", "status": 200, "headers": []})
        return await send({"type": "http.response.body", "body": str(served["GET"]).encode()})
    if scope["type"] == "http":
        served[scope["method"]] = served.get(scope["method"], 0) + 1
    if args.hilos:
        anyio.to_thread.current_default_thread_limiter().total_tokens = args.hilos
    if scope["type"] != "http" or "/live" in scope["path"] or (args.fila_aparte_para_la_mesa and scope["method"] != "GET"):
        return await app(scope, receive, send)
    async with in_flight:
        await app(scope, receive, send)


uvicorn.run(limited, host="127.0.0.1", port=args.puerto, log_level="warning")
