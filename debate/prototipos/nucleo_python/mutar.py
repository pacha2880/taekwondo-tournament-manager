import subprocess, pathlib, os, shutil, sys
src=open("/tmp/b-2r/py/nucleo.py").read(); D="/tmp/b-2r/mut"; shutil.rmtree(D,ignore_errors=True); shutil.copytree("/tmp/b-2r/py",D)
cand="(own.fought_loser(), other.fought_loser(), gone_of(own.outcome), gone_of(other.outcome))"
M=[("bronce: retirado antes que el que peleó",cand,"(own.fought_loser(), gone_of(own.outcome), other.fought_loser(), gone_of(other.outcome))"),
("bronce: primero la otra semifinal",cand,"(other.fought_loser(), own.fought_loser(), gone_of(own.outcome), gone_of(other.outcome))"),
("sin plata por retiro ante el campeón","own.fought_loser() or gone_of(own.outcome)\n","own.fought_loser()\n"),
("un retiro no cuenta como rival","case Fought() | Abandoned() | Withdrawn():\n                return True\n            case Pending()","case Fought() | Abandoned():\n                return True\n            case Withdrawn() | Pending()"),
("abandono con rounds no es perder peleando","case Fought(w) | Abandoned(w):\n                return self.blue","case Fought(w):\n                return self.blue"),
("deshacer no limpia la inspección","= Phase.PENDING, False, False","= Phase.PENDING, nxt.red_inspected, False"),
("corregir no baja de ready a called","            if nxt.phase == Phase.READY:\n                nxt.phase = Phase.CALLED\n",""),
("plazo con >=","now - m.finished_at > window","now - m.finished_at >= window")]
env={**os.environ,"REPETICION":D+"/correr.sh"}
for n,a,b in [x for x in M if x[0].startswith(("deshacer","corregir"))]:
    assert src.count(a)==1,(n,src.count(a)); open(D+"/nucleo.py","w").write(src.replace(a,b))
    t=subprocess.run(["/root/.local/bin/pyright","--pythonversion","3.12","nucleo.py"],cwd=D,capture_output=True,text=True).stdout.strip().splitlines()[-1]
    r=[]
    for args in (["azar","4","4000","5"],):
        x=subprocess.run([sys.executable,"repite.py",*args],cwd=D,env=env,capture_output=True,text=True); r.append(x.stdout.splitlines()[0].split(", ")[2].split(";")[0] if x.stdout else "FALLA: "+x.stderr.strip().splitlines()[-1][:80])
    print(n,"|",t,"|"," | ".join(r),flush=True)
