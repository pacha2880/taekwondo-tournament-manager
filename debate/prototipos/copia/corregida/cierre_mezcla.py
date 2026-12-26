import sys, corre_recarga as c
c.V["mezcla"]=(["--avance"],"mezcla")
for x in sys.argv[1:]:
    v,r=x.split(":"); print(x,end=" ",flush=True)
    c.corre(v,float(r),pausa=6,modo="resumen",cada=20,seg=30,extra=("--solo_inscripciones",)+(("--podio",) if "copia" in v else ()))
