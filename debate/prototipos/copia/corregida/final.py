import corre_recarga as c
c.V["hoy"]=([],"hoy")
for _ in range(2):
    c.corre("hoy",0.5,cada=10,modo="hoy",seg=20)
    c.corre("avance+copia",0.5,cada=10,modo="resumen",seg=20,extra=("--juntas","--podio"))
