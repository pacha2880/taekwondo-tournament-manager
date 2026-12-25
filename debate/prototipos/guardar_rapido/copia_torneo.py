# deshacer un solo torneo en Postgres: guardar sus filas del dia y volver a ponerlas, sin tocar los otros
from com import *
base("tkd_c1"); e=sa.create_engine(SU+"tkd_c1"); import hashlib
def huella(t,op): 
    return ej(f"select md5(string_agg(x::text,'|' order by x::text)) from (select m.* from matches m join brackets b on b.id=m.bracket_id where b.tournament_id {op} {t}) x","tkd_c1")[0][0], ej(f"select md5(string_agg(x::text,'|' order by x::text)) from (select r.* from round_scores r join matches m on m.id=match_id join brackets b on b.id=m.bracket_id where b.tournament_id {op} {t}) x","tkd_c1")[0][0]
antes,otros=huella(5,"="),huella(5,"<>"); a=time.perf_counter()
with e.begin() as d:
    f={t:d.scalar(sa.text(f"select coalesce(json_agg(x),'[]')::text from (select {q}) x")) for t,q in {"matches":"m.* from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=5","round_scores":"r.* from round_scores r join matches m on m.id=match_id join brackets b on b.id=m.bracket_id where b.tournament_id=5"}.items()}
print("copiar",round(1000*(time.perf_counter()-a)),"ms",round(sum(map(len,f.values()))/1024),"KB")
p=sirve("tkd_c1",9400,pb=5433,cpu=0)
for m,*_ in ej(LISTOS,"tkd_c1")[:30]:
    for n in (1,2): assert httpx.post(f"http://127.0.0.1:9400/api/v1/matches/{m}/rounds",headers=H,json={"round_number":n,"red_points":9,"blue_points":3}).status_code==201
p.kill(); p.wait(); print("cambio",huella(5,"=")!=antes); a=time.perf_counter()
with e.begin() as d:
    d.execute(sa.text("select 1 from tournaments where id=5 for update"))
    d.execute(sa.text("delete from round_scores where match_id in (select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=5)"))
    cols=[c for c, in d.execute(sa.text("select column_name from information_schema.columns where table_name='matches' and column_name not in ('id')"))]
    d.execute(sa.text(f"update matches m set {','.join(f'{c}=x.{c}' for c in cols)} from json_populate_recordset(null::matches, cast(:j as json)) x where x.id=m.id"),{"j":f["matches"]})
    d.execute(sa.text("insert into round_scores select * from json_populate_recordset(null::round_scores, cast(:j as json))"),{"j":f["round_scores"]})
print("volver",round(1000*(time.perf_counter()-a)),"ms; igual que antes",huella(5,"=")==antes,"; otros torneos intactos",huella(5,"<>")==otros); e.dispose()
