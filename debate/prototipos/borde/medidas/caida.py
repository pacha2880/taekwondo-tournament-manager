import asyncio, os, signal, subprocess, sys, time, re
import httpx, sqlalchemy as sa
import mesa
from http_medida import ROOT, wait_until_up
from paginas import limit_cpu
PY, BORDE, N = "http://127.0.0.1:9190", "http://127.0.0.1:9192", 100
COPIA = "tkd_c"
def python():
    env = {**os.environ, "DATABASE_URL": f"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/{COPIA}", "CLOSING_EMAILS_WATCHER": "off"}
    p = subprocess.Popen([sys.executable, "-W", "ignore", "servidor.py", "--puerto", "9190", "--pedidos-a-la-vez", "12", "--avisar", BORDE], env=env)
    limit_cpu(p.pid, 0.5); return p
class Pantallas:
    def __init__(s, base): s.base, s.vivas, s.llegadas = base, 0, []
    async def una(s, http, t):
        try:
            async with http.stream("GET", f"{s.base}/api/v1/tournaments/{t}/live/stream") as r:
                s.vivas += 1
                async for l in r.aiter_lines():
                    if l.startswith("data:"): s.llegadas.append(time.perf_counter())
        except httpx.HTTPError: pass
        s.vivas -= 1
async def pagina(http, t):
    a = time.perf_counter()
    cs = (await http.get(f"/api/v1/categories?tournament_id={t}&has_registrants=true")).json()
    rs = await asyncio.gather(http.get(f"/api/v1/tournaments/{t}"), *[http.get(f"/api/v1/categories/{c['id']}/bracket") for c in cs if c["has_bracket"]])
    return {"s": round(time.perf_counter()-a, 2), "respuestas": len(rs)+1, "con 200": 1+sum(r.status_code == 200 for r in rs), "marcadas viejas": sum(r.headers.get("x-foto-vieja") == "true" for r in rs)}
async def main():
    mesa.fresh_copy(COPIA)
    with sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{COPIA}").connect() as db:
        t = db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
        ms = list(db.scalars(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' and m.athlete_red_id is not null and m.athlete_blue_id is not null and m.area_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.queue_position, m.id"), {"t": t}))
    from app.auth import create_access_token
    H = {"Authorization": f"Bearer {create_access_token('admin')}"}
    p = python(); wait_until_up(PY); borde = mesa.start_edge("aviso")
    lim = httpx.Limits(max_connections=400, keepalive_expiry=2)
    try:
        async with httpx.AsyncClient(base_url=BORDE, timeout=60, limits=lim) as b, httpx.AsyncClient(base_url=PY, timeout=60, limits=lim) as d:
            print("primera carga por el borde", await pagina(b, t))
            sb, sd = Pantallas(BORDE), Pantallas(PY)
            tareas = [asyncio.create_task(s.una(h, t)) for s, h in ((sb, b), (sd, d)) for _ in range(N)]
            await asyncio.sleep(6); print("pantallas vivas", sb.vivas, sd.vivas)
            async def guardar(m, n=1):
                sb.llegadas.clear(); sd.llegadas.clear(); a = time.perf_counter()
                r = await d.post(f"/api/v1/matches/{m}/rounds", json={"round_number": n, "red_points": 9, "blue_points": 3}, headers=H); g = time.perf_counter()
                await asyncio.sleep(2)
                f = lambda s: (len(s.llegadas), round(max(s.llegadas)-g, 2)) if s.llegadas else None
                print("round", r.status_code, f"guardar {round((g-a)*1000)} ms; última pantalla tras el guardado: borde", f(sb), "directo", f(sd))
            for m in ms[:4]: await guardar(m)
            print("página por el borde", await pagina(b, t)); 
            x = await b.get(f"/pagina/{t}"); print("página en un pedido", x.status_code, len(x.content)//1024, "KB", round(x.elapsed.total_seconds(), 3), "s")
            p.kill(); p.wait(); muerto = time.perf_counter(); await asyncio.sleep(1)
            print("MUERTO: pantallas vivas borde/directo", sb.vivas, sd.vivas)
            print("página por el borde", await pagina(b, t))
            try: await pagina(d, t)
            except httpx.HTTPError as e: print("página directa", type(e).__name__)
            await b.post("/_cambio", json={"todo": True}, headers={"x-secreto": "local"})
            print("página por el borde con todo marcado sucio", await pagina(b, t))
            mesa.stop_edge(borde)
            await asyncio.sleep(1)
            shutil_rm = mesa.subprocess  # conserva el estado
            import shutil; orig = shutil.rmtree; shutil.rmtree = lambda *a, **k: None
            borde = mesa.start_edge("aviso"); shutil.rmtree = orig
            print("borde reiniciado con Python muerto", await pagina(b, t))
            tareas += [asyncio.create_task(sb.una(b, t)) for _ in range(N)]; await asyncio.sleep(3); print("pantallas vivas", sb.vivas)
            a = time.perf_counter(); p = python(); wait_until_up(PY); print("Python volvió en", round(time.perf_counter()-a, 1), "s (0,5 CPU, sin alembic)")
            await asyncio.sleep(2.5)
            await guardar(ms[4]); print("página por el borde", await pagina(b, t)); print("otra", await pagina(b, t))
            p.send_signal(signal.SIGSTOP)
            print("COLGADO: página por el borde", await pagina(b, t))
            await b.post("/_cambio", json={"todo": True}, headers={"x-secreto": "local"})
            print("colgado y todo sucio", await pagina(b, t))
            p.send_signal(signal.SIGCONT)
            for x in tareas: x.cancel()
    finally:
        p.send_signal(signal.SIGCONT); p.kill(); mesa.stop_edge(borde)
asyncio.run(main())
