import resource, sys, time, os
sys.path.insert(0,"repo-w")
g=lambda: int(open("/proc/self/status").read().split("VmRSS:")[1].split()[0])//1024
p=lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024
an=lambda: int(open("/proc/self/smaps_rollup").read().split("Anonymous:")[1].split()[0])//1024
a=g(); t=time.time(); import app.main; print("python vacío",a,"MB; importada",g(),"MB;",round(time.time()-t,2),"s")
print("anónima",an(),"MB")
from app.services import team
t=time.process_time(); h=team.hash_password("x"*12); print("tras una contraseña: pico",p(),"MB, CPU",round((time.process_time()-t)*1000),"ms")
