import sys, corre_recarga as c
c.V["hoy"]=([],"hoy")
CASOS={"hoy":("hoy","hoy",()),"1a3":("avance","resumen",("--solo_inscripciones",)),"1a3 y llave":("avance","resumen",("--juntas",)),"1a4":("avance+copia","resumen",("--solo_inscripciones","--podio")),"tope 3":("hoy","hoy",("--fila","--solo_inscripciones"))}
CARGAS={"suave":dict(pausa=6,cada=20,seg=45),"dura":dict(pausa=1,cada=10,seg=20)}
for x in sys.argv[1:]:
    caso,carga=x.split("/"); v,m,e=CASOS[caso]
    print(x,end=" ",flush=True); c.corre(v,0.5,modo=m,extra=e,**CARGAS[carga])
