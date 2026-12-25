import os,sys,subprocess,time,httpx,json,sqlalchemy as sa
from corre import base,BASE,PY,wait_until_up,create_access_token
flags=sys.argv[1:]
base(); e=sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{BASE}",isolation_level="AUTOCOMMIT",poolclass=sa.pool.NullPool)
q=lambda s,**k: e.connect().execute(sa.text(s),k)
px=subprocess.Popen([sys.executable,"retardo.py","--escucha","9320","--destino","5433","--ida-y-vuelta-ms","2.4"]); time.sleep(.7)
env={**os.environ,"DATABASE_URL":f"postgresql+psycopg://taekwondo:taekwondo@localhost:9320/{BASE}","CLOSING_EMAILS_WATCHER":"off","CORS_ORIGINS":"https://kike.example","ALLOWED_ORIGINS":"https://kike.example"}
p=subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto","9311","--copia",*flags],env=env,stderr=open("err.log","w"))
H={"Authorization":"Bearer "+create_access_token("admin")}
def g(path,**h): 
    r=c.get("/api/v1"+path,headers=h); return r
try:
    wait_until_up(PY); c=httpx.Client(base_url=PY,timeout=40)
    tid=list(q("select max(id) from tournaments where status='IN_PROGRESS'"))[0][0]
    # 1. lo que ve la mesa al cerrar una llave de 2: el podio que pide sin token
    row=list(q("select m.id,b.category_id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and b.size=2 and m.status='PENDING' and b.category_id is not null and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists(select 1 from round_scores r where r.match_id=m.id) limit 6",t=tid))
    viejos=0; det=[]
    for m,cat in row:
        pod=lambda: next((x for x in g(f"/tournaments/{tid}/podiums").json() if x["category_id"]==cat),None)
        g(f"/tournaments/{tid}/podiums"); time.sleep(.3); 
        for n in (1,2): 
            r=c.post(f"/api/v1/matches/{m}/rounds",headers=H,json={"round_number":n,"red_points":9,"blue_points":3}); assert r.status_code==201,r.text
            if n==1: g(f"/tournaments/{tid}/podiums")
        a=pod(); time.sleep(6); g(f"/tournaments/{tid}/podiums"); b=pod(); det.append(a!=b); 
    print("1. podio leido justo despues del ultimo round, distinto del definitivo:",sum(det),"de",len(det))
    # 2. borrador
    d=c.post("/api/v1/tournaments",headers=H,json={"name":"Oculto","date":"2027-05-01","location":"x"}); did=d.json().get("id"); print("2. crear",d.status_code,d.text[:120] if d.status_code!=201 else "")
    for path in (f"/tournaments/{did}",f"/categories?tournament_id={did}"):
        print("   borrador con token",g(path,**H).status_code,"y despues sin token",g(path).status_code, "largo",len(g(path).text))
    print("   lista sin token lo muestra:", any(t["id"]==did for t in g("/tournaments").json()))
    # 3. inscritos antes de publicar
    ab=list(q("select min(c.id) from categories c join tournaments t on t.id=c.tournament_id where t.name='Copa en pesaje' and exists(select 1 from registrations r where r.category_id=c.id)"))[0][0]
    ath=list(q("select a.id,a.name from athletes a join registrations r on r.athlete_id=a.id where r.category_id=:c limit 1",c=ab))[0]
    print("3. inscritos",g(f"/categories/{ab}/registrants").status_code, "campos",sorted(g(f"/categories/{ab}/registrants").json()[0]))
    # correccion del nombre
    def hasta(pred,lim=15):
        a=time.perf_counter()
        while time.perf_counter()-a<lim:
            if pred(): return round(time.perf_counter()-a,2)
            time.sleep(.1)
        return f">{lim}"
    r=c.patch(f"/api/v1/athletes/{ath[0]}",headers=H,json={"name":"Nombre Corregido"}); print("4. cambiar nombre",r.status_code,r.text[:90])
    print("   el nombre viejo se siguio dando (s), con alguien pidiendo:",hasta(lambda: ath[1] not in g(f"/categories/{ab}/registrants").text))
    # con visita suelta
    g(f"/categories/{ab}/registrants"); time.sleep(1.2); r=c.patch(f"/api/v1/athletes/{ath[0]}",headers=H,json={"name":"Otro Nombre"}); time.sleep(3.5); print("   visita suelta 3,5 s despues trae el viejo:","Nombre Corregido" in g(f"/categories/{ab}/registrants").text); 
    time.sleep(.5)
    # 5. cabeceras y formas
    k=f"/categories/{ab}/registrants"
    a,b=g(k),g(k); print("5. cabeceras",dict(a.headers),"iguales:",{x:v for x,v in a.headers.items() if x!='date'}=={x:v for x,v in b.headers.items() if x!='date'})
    print("   con Origin",g(k,Origin="https://kike.example").headers.get("access-control-allow-origin"),"token malo",g(k,Authorization="Bearer x").status_code,"HEAD",c.head("/api/v1"+k).status_code,"404",g("/categories/999999").status_code,"admin sin token",g("/athletes").status_code)
    # 6. retirar algo y luego cortar la base
    g(k); r=c.patch(f"/api/v1/athletes/{ath[0]}",headers=H,json={"name":"Borrado Pedido"}); px.kill(); px.wait(); print("6. nombre quitado y base cortada enseguida"); 
    a=time.perf_counter(); ult=None; cods={}
    while time.perf_counter()-a<14:
        try: x=g(k); cods[x.status_code]=cods.get(x.status_code,0)+1; ult=("Otro Nombre" in x.text) and time.perf_counter()-a or ult
        except httpx.HTTPError as z: cods[type(z).__name__]=cods.get(type(z).__name__,0)+1
        time.sleep(.5)
    print("   a los 14 s sigue mostrando el nombre quitado hasta el segundo",ult and round(ult,1),cods)
finally:
    for x in (p,px):
        if x.poll() is None: x.kill(); x.wait()
