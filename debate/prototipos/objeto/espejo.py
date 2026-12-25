import json, sys, psycopg
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
db=psycopg.connect(f"host=localhost port=5433 dbname={sys.argv[1]} user=taekwondo password=taekwondo")
MAY={"status","phase","win_method"}
class H(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(s,*a): pass
    def do_POST(s):
        n=s.headers.get("content-length")
        if n: b=s.rfile.read(int(n))
        else:
            b=b""
            while (k:=int(s.rfile.readline(),16)): b+=s.rfile.read(k); s.rfile.readline()
            s.rfile.readline()
        with db.transaction():
            for lote in json.loads(b):
                for x in lote:
                    f={k:(v.upper() if k in MAY and v else bool(v) if k.endswith("_inspected") else v) for k,v in x["f"].items()}
                    c=list(f); db.execute(f"insert into {x['t']}({','.join(c)}) values({','.join(['%s']*len(c))}) on conflict(id) do update set {','.join(k+'=excluded.'+k for k in c if k!='id')}",list(f.values()))
        s.send_response(200); s.send_header("content-length","0"); s.end_headers()
ThreadingHTTPServer(("127.0.0.1",9396),H).serve_forever()
