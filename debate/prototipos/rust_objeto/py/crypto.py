import httpx,jwt,time,statistics as st
from argon2 import PasswordHasher
import sys; pid=sys.argv[1]
c=httpx.Client(base_url="http://127.0.0.1:9555",timeout=60); k=open("/tmp/r-4/py/privada.pem").read(); n=int(time.time())
def cpu(): f=open(f"/proc/{pid}/stat").read().rsplit(")",1)[1].split(); return (int(f[11])+int(f[12]))*10
tok=jwt.encode({"sub":"x","aud":"tkd","exp":n+999},k,algorithm="RS256")
h=PasswordHasher().hash("clave-de-prueba")
for lab,path,hd,rep,div in (("RS256 x50","/rs256?veces=50",{"x-token":tok},5,50),("argon2 "+h[:32],"/argon2",{"x-hash":h},6,1)):
    c0=cpu(); a=[]
    for _ in range(rep): t=time.time(); r=c.get(path,headers=hd); a.append((time.time()-t)*1000/div)
    print(lab,r.status_code,r.text,f"mediana {st.median(a):.1f} ms, CPU {(cpu()-c0)/rep/div:.1f} ms")
pub=open("/tmp/r-4/w/clave_publica.pem").read(); t=time.time(); [jwt.decode(tok,pub,algorithms=["RS256"],audience="tkd") for _ in range(50)]; print("RS256 Python nativo",(time.time()-t)*20,"ms")
t=time.time(); PasswordHasher().verify(h,"clave-de-prueba"); print("argon2 Python nativo",(time.time()-t)*1000)
print(c.get("/rs256",headers={"x-token":tok[:-6]+"AAAAAA"}).text)
import json; r=c.get("/objeto/historia"); a=[]; 
for _ in range(20): t=time.time(); c.get("/objeto/historia"); a.append((time.time()-t)*1000)
print("informe que cruza torneos",len(r.json()),"clubes",f"{st.median(a):.1f} ms",r.json()[0])
