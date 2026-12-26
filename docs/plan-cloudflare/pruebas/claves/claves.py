import time, httpx, statistics
from argon2 import PasswordHasher
for name, h in (("hoy 64 MiB t3 p4", PasswordHasher()), ("19 MiB t2 p1", PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1))):
    x = h.hash("clave de prueba ñ")
    t=[]; 
    for _ in range(10):
        a=time.perf_counter(); h.verify(x,"clave de prueba ñ"); t.append(time.perf_counter()-a)
    w=[]
    for _ in range(10):
        a=time.perf_counter(); r=httpx.post("http://127.0.0.1:9300",json={"hash":x,"password":"clave de prueba ñ"},timeout=30); w.append(time.perf_counter()-a)
    bad=httpx.post("http://127.0.0.1:9300",json={"hash":x,"password":"otra"}).text
    print(name, x[:32], "python ms", round(statistics.median(t)*1000), "workerd ms", round(statistics.median(w)*1000), r.text, bad)
w=[]
for _ in range(10):
    a=time.perf_counter(); r=httpx.post("http://127.0.0.1:9300",json={"mode":"scrypt","password":"x"}); w.append(time.perf_counter()-a)
print("scrypt nativo N=2^14 p=5 ms", round(statistics.median(w)*1000), r.text)
