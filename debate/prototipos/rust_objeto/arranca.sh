cd /tmp/r-4/w; . /home/claude/work/env.sh; export CARGO_TARGET_DIR=/tmp/r-4/target PATH=/home/claude/work/cargo/bin:/home/claude/work/wpy/node_modules/.bin:$PATH WRANGLER_SEND_METRICS=false
[ -f /tmp/r-4/dev.pid ] && kill -- -$(cat /tmp/r-4/dev.pid) 2>/dev/null
for i in $(seq 30); do curl -s -o /dev/null localhost:9550/nada || break; sleep .3; done
if [ "$1" = build ]; then s=$(date +%s.%N); worker-build --release > ../out/build.log 2>&1 || { grep -A8 ^error ../out/build.log; exit 1; }; echo "compilar: $(echo "$(date +%s.%N)-$s"|bc) s, $(stat -c %s build/index_bg.wasm) bytes, gzip $(gzip -9c build/index_bg.wasm|wc -c)"; fi
rm -rf .wrangler/state; wrangler d1 execute tkd --local --file ../out/base.sql > ../out/d1.log 2>&1 || tail ../out/d1.log
setsid nohup wrangler dev --port 9550 --inspector-port 9551 > ../out/dev.log 2>&1 &
sleep .2; pgrep -f "wrangler dev --port 9550" | head -1 > /tmp/r-4/dev.pid
for i in $(seq 60); do curl -s -o /dev/null localhost:9550/nada && break; sleep .5; done
curl -s -X POST --data-binary @../out/base.json localhost:9550/objeto/importar; echo
