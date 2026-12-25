from com import *; import threading
base("tkd_c1"); p=sirve("tkd_c1",9400,"--pocos",pb=6001,cpu=0); pares={}
try:
    for m,*_ in ej(LISTOS,"tkd_c1")[:40]:
        o=[]; t=[threading.Thread(target=lambda: o.append(httpx.post(f"http://127.0.0.1:9400/api/v1/matches/{m}/rounds",headers=H,json={"round_number":1,"red_points":5,"blue_points":1}).status_code)) for _ in range(2)]
        [z.start() for z in t]; [z.join() for z in t]; o=tuple(sorted(o)); pares[o]=pares.get(o,0)+1
    print("dos celulares a la vez, pocos viajes:",pares)
finally: p.kill(); p.wait()
