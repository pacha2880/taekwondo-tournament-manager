import argparse
import os
import sys
from pathlib import Path

import sqlalchemy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CLOSING_EMAILS_WATCHER", "off")
os.environ.setdefault("SECRET_KEY", "medida-local-solo-para-la-prueba-0123456789")

parser = argparse.ArgumentParser()
parser.add_argument("--puerto", type=int, required=True)
parser.add_argument("--conexiones", type=int, default=None)
parser.add_argument("--hilos", type=int, default=None)
parser.add_argument("--pedidos-a-la-vez", type=int, default=None)
args = parser.parse_args()

if args.conexiones:
    original = sqlalchemy.create_engine
    sqlalchemy.create_engine = lambda url, **kwargs: original(url, **{**kwargs, "pool_size": args.conexiones, "max_overflow": 0})

import asyncio  # noqa: E402

import anyio.to_thread  # noqa: E402
import uvicorn  # noqa: E402

from app.main import app  # noqa: E402


in_flight = asyncio.Semaphore(args.pedidos_a_la_vez or 10_000)


async def limited(scope, receive, send):
    if args.hilos:
        anyio.to_thread.current_default_thread_limiter().total_tokens = args.hilos
    if scope["type"] != "http" or "/live" in scope["path"]:
        return await app(scope, receive, send)
    async with in_flight:
        await app(scope, receive, send)


uvicorn.run(limited, host="127.0.0.1", port=args.puerto, log_level="warning")
