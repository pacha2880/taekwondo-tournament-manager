kill $(cat /tmp/r-4/workerd.pid) 2>/dev/null; sleep .5; rm -rf /tmp/r-4/out/estado; mkdir -p /tmp/r-4/out/estado; cd /tmp/r-4/directo
setsid nohup /home/claude/work/wpy/node_modules/@cloudflare/workerd-linux-64/bin/workerd serve c.capnp > ../out/workerd.log 2>&1 & echo $! > /tmp/r-4/workerd.pid; sleep 1
curl -s -X POST --data-binary @/tmp/r-4/out/base.json localhost:9555/objeto/importar >/dev/null
