import sys; sys.path.insert(0,'/home/claude/taekwondo-tournament-manager')
from collections import Counter
from sqlalchemy import select
from app.database import SessionLocal
from app.models import *
from app.services import results as R
with SessionLocal() as db:
    for t in db.scalars(select(Tournament).order_by(Tournament.id)):
        if t.status.name!="FINISHED": continue
        base=R.club_ranking(db,t); cats=R.load_categories(db,t); meds=R.category_medals(cats)
        sinpelear=[m for m in meds if m.without_fight and m.category.bracket]
        solos=[m for m in meds if m.without_fight and not m.category.bracket]
        club=lambda a: db.get(Athlete,a).club.name
        pts={c.club_name:c.points for c in base}
        fest={c.club_name:c.festival*t.points_festival for c in base}
        tot=sum(pts.values())
        def orden(p): return [k for k,_ in sorted(p.items(),key=lambda x:(-x[1],x[0]))]
        q=dict(pts)
        for m in sinpelear: q[club(m.medals[0])]-= t.points_gold-t.points_without_fight
        f={k:v-fest[k] for k,v in pts.items()}
        A,B,C=orden(pts),orden(q),orden(f)
        print(t.name,"| puntos",t.points_gold,t.points_silver,t.points_bronze,t.points_without_fight,t.points_festival,"| clubes",len(pts),"| oros de llave sin pelear",len(sinpelear),"solos",len(solos),"| festival niños",sum(c.festival for c in base),f"= {sum(fest.values())/tot:.0%} de los puntos","| podio hoy",A[:3],"| oro sin pelear=1:",B[:3],"cambian",sum(x!=y for x,y in zip(A,B)),"| sin festival",C[:3],"cambian",sum(x!=y for x,y in zip(A,C)))
        # ausencias: 15 % de Festival
        g=[r for c in cats if c.is_festival for r in c.registrations]
        import random; ch=0
        for s in range(200):
            rng=random.Random(s); p=dict(pts)
            for r in g:
                if rng.random()<.15: p[r.athlete.club.name]-=t.points_festival
            ch+=orden(p)[0]!=A[0]
        print("   si falta 15 % de Festival: cambia el club campeón en",ch/2,"% de 200 sorteos; ventaja del primero",pts[A[0]]-pts[A[1]])
