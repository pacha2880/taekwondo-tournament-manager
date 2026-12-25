import subprocess, os, signal, time, httpx
p = subprocess.Popen(["bash", "/tmp/t-4/corre_arg.sh"], start_new_session=True)
try:
    for _ in range(150):
        try: httpx.get("http://127.0.0.1:9520/health", timeout=2); break
        except httpx.HTTPError: time.sleep(.1)
    for path in ("/", "/", "/", "/node"):
        t = time.perf_counter(); r = httpx.get("http://127.0.0.1:9520" + path, timeout=20); print(path, r.status_code, r.text[:200], round(time.perf_counter() - t, 3))
finally: os.killpg(p.pid, signal.SIGKILL)
from argon2.low_level import hash_secret_raw, Type
for _ in range(2): t=time.perf_counter(); h=hash_secret_raw(b"clave",b"0123456789abcdef",3,65536,4,32,Type.ID).hex(); print("python nativo",h[:16],round(time.perf_counter()-t,3))
