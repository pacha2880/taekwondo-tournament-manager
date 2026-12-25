import argparse, asyncio, os, sys
R='/home/claude/taekwondo-tournament-manager'
sys.path[:0]=[R,'/tmp/a-3']; sys.dont_write_bytecode=True
p=argparse.ArgumentParser(); p.add_argument("--puerto",type=int,required=True)
for f in ("copia","avance","juntas"): p.add_argument("--"+f,action="store_true")
a=p.parse_args()
import uvicorn
from app.main import app
if a.avance or a.juntas:
    import avance
    if a.juntas: avance.cargas_juntas()
S=asyncio.Semaphore(12)
async def limited(s,r,w):
    if s["type"]!="http" or "/live" in s["path"]: return await app(s,r,w)
    async with S: await app(s,r,w)
from app.services import live_board
final=limited
if a.copia:
    import copia; final=copia.public_reads_from_a_copy(limited)
uvicorn.run(final,host="127.0.0.1",port=a.puerto,log_level="warning")
