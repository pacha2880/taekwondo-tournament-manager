import corre_recarga as c
c.V["hoy"]=([],"hoy")
c.corre("hoy",0.5,pausa=6,cada=20,modo="hoy",seg=45)
c.corre("avance+copia",0.5,pausa=6,cada=20,modo="resumen",seg=45,extra=("--juntas","--podio"))
