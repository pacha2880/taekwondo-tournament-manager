import asyncio, os, statistics, subprocess, sys, json
from pathlib import Path
M="/home/claude/taekwondo-tournament-manager/debate/medidas"
sys.path.insert(0, M); sys.dont_write_bytecode=True
from http_medida import burst, cpu_seconds, percentile, wait_until_up
from rutas import routes
from app.auth import create_access_token
V310="/home/claude/work/venv310/bin/python"; V314="/tmp/p-4/v314/bin/python"
U="postgresql+psycopg://taekwondo:taekwondo@localhost:%d/tkd_p"
cases={"hoy (3.10, pool, 2,4 ms)":(V310,"repo",6001),
 "versiones Pyodide 3.14, pool, 2,4 ms":(V314,"repo",6001),
 "forma Worker: NullPool por pooler al lado, base a 2,4 ms":(V314,"repo-w",9593),
 "NullPool directo a 2,4 ms, sin pooler":(V314,"repo-w",6001),
 "forma Worker, base local":(V314,"repo-w",9591)}
admin={"Authorization":"Bearer "+create_access_token("admin")}
want=sys.argv[1:] 
paths=[(n,p,a) for n,p,a in routes(U%5433)]
def rss(pid):
    s=Path(f"/proc/{pid}/status").read_text(); g=lambda k:int(s.split(k)[1].split()[0])//1024
    return g("VmRSS:"),g("VmHWM:")
port=9594
for name,(py,repo,db) in cases.items():
    port+=1
    env={**os.environ,"DATABASE_URL":U%db,"CLOSING_EMAILS_WATCHER":"off","PYTHONDONTWRITEBYTECODE":"1"}
    s=subprocess.Popen([py,"-W","ignore","-m","uvicorn","app.main:app","--port",str(port),"--log-level","warning"],cwd=f"/tmp/p-4/{repo}",env=env)
    url=f"http://127.0.0.1:{port}"
    try:
        wait_until_up(url); r0=rss(s.pid)
        import httpx
        for n,p,a in paths:
            h=admin if a else {}
            r=httpx.get(url+p,headers=h,timeout=60); 
            if r.status_code!=200: print(n,r.status_code,r.text[:200])
            if want and not any(w in n for w in want): continue
            b=cpu_seconds(s.pid); t=asyncio.run(burst(url,p,h,1.5,1)); c=(cpu_seconds(s.pid)-b)*1000/len(t)
            print(f"{name:58} {n:40} p50 {statistics.median(t)*1000:7.1f}  CPU {c:6.1f}  n {len(t)}",flush=True)
        print(name,"RSS al importar/tras usar todas, pico:",r0[0],rss(s.pid),flush=True)
    finally: s.kill(); s.wait()
