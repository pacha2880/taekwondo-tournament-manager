import subprocess,sys,os,httpx,time,gzip
from http_medida import cpu_seconds, wait_until_up
p=subprocess.Popen([sys.executable,"-W","ignore","servidor_a.py","--puerto","9190","--foto"],env={**os.environ,"DATABASE_URL":"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/tkd_c2r","CLOSING_EMAILS_WATCHER":"off"})
try:
    wait_until_up("http://127.0.0.1:9190")
    with httpx.Client(base_url="http://127.0.0.1:9190",trust_env=False) as h:
        for k in ("publication/summary","publication"):
            b=h.get(f"/api/v1/tournaments/5/{k}").content; print(k,len(b),"gzip",len(gzip.compress(b,6)))
        for _ in range(2):
            c=cpu_seconds(p.pid); [h.get("/api/v1/tournaments/5/publication/summary") for _ in range(3000)]; print("CPU ms/pedido",(cpu_seconds(p.pid)-c)/3)
finally: p.kill(); p.wait()
