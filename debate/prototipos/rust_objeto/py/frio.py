import subprocess,time,httpx,sys,glob
wb=glob.glob("/home/claude/work/wpy/node_modules/**/workerd-linux-64/bin/workerd",recursive=True)[0]
for _ in range(5):
    p=subprocess.Popen([wb,"serve","c.capnp"],cwd="/tmp/r-4/directo",stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); t=time.perf_counter(); a=None
    import socket
    while True:
        try: socket.create_connection(("127.0.0.1",9555),.2).close(); break
        except OSError: time.sleep(.001)
    a=time.perf_counter(); httpx.get("http://127.0.0.1:9555/nada"); b=time.perf_counter(); r=httpx.get("http://127.0.0.1:9555/objeto/categories?tournament_id=5&has_registrants=true"); c=time.perf_counter(); assert r.status_code==200
    print(f"proceso a puerto {(a-t)*1000:.0f} ms, primer pedido {(b-a)*1000:.0f}, primera lectura del objeto {(c-b)*1000:.0f}"); p.kill(); p.wait()
