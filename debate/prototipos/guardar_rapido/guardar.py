from com import *
# un round tras otro, de a uno; primero y final por separado
for v in range(2):
  for pb,ms in ((5433,.06),(6001,2.4),(6005,6.5)):
    for fl in ((),("--pocos",)):
        base("tkd_c1"); p=sirve("tkd_c1",9400,*fl,pb=pb)
        try:
            with httpx.Client(base_url="http://127.0.0.1:9400/api/v1",headers=H,timeout=30) as c:
                t={1:[],2:[]}
                for i,(m,*_) in enumerate(ej(LISTOS,"tkd_c1")[:50]):
                    for n in (1,2):
                        a=time.perf_counter(); r=c.post(f"/matches/{m}/rounds",json={"round_number":n,"red_points":9,"blue_points":3}); assert r.status_code==201,r.text
                        if i>=5: t[n].append(1000*(time.perf_counter()-a))
                        time.sleep(.02)
            x=sorted(t[1]+t[2]); print("base a",ms,"ms","pocos viajes" if fl else "hoy","p50 round 1",round(st.median(t[1])),"round que termina",round(st.median(t[2])),"p95 todos",round(x[int(len(x)*.95)]),flush=True)
        finally: p.kill(); p.wait()
