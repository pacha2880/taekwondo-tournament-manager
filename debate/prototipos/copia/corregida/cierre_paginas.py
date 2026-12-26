import sys, corre_recarga as c
for x in sys.argv[1:]:
    print(x,end=" ",flush=True); c.corre("avance",float(x),0.5 and 1,modo="resumen",cada=10,seg=18,extra=("--solo_inscripciones",))
