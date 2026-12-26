import argparse, asyncio, os, sys
R='/home/claude/taekwondo-tournament-manager'
sys.path[:0]=[R,'/tmp/fin']; sys.dont_write_bytecode=True
p=argparse.ArgumentParser(); p.add_argument("--puerto",type=int,required=True)
for f in ("copia","avance","juntas","fila","podio","fila1","solo_inscripciones"): p.add_argument("--"+f,action="store_true")
a=p.parse_args()
import uvicorn
from app.main import app
if a.avance or a.juntas:
    import avance
    if a.juntas or a.solo_inscripciones: avance.cargas_juntas(llave=a.juntas)
S=asyncio.Semaphore(12); L=asyncio.Semaphore(1 if a.fila1 else 3)
async def limited(s,r,w):
    if s["type"]!="http" or "/live" in s["path"]: return await app(s,r,w)
    if (a.fila or a.fila1) and s["method"]=="GET":
        async with L: return await app(s,r,w)
    async with S: await app(s,r,w)
from app.services import live_board
final=limited
if a.copia:
    copia=__import__("copia_podio" if a.podio else "copia"); final=copia.public_reads_from_a_copy(limited)
uvicorn.run(final,host="127.0.0.1",port=a.puerto,log_level="warning")
