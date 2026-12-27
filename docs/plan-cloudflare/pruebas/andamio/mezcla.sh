export DOUBLE_KEY=/home/claude/work/juez/k.pem SECRET_KEY=clave-de-prueba-solo-para-pytest-0123456789 CLOSING_EMAILS_WATCHER=off OBJETO=127.0.0.1:9721/mixto JUEZ_URL=http://127.0.0.1:9721 WRANGLER_SEND_METRICS=false CI=1
export PYTHONPATH=.:/home/claude/work/do:/home/claude/work/mixto; unset DATABASE_URL
cd /home/claude/work/mixto; rm -rf /tmp/mixto-estado; npx wrangler dev --port 9721 --inspector-port 9241 --persist-to /tmp/mixto-estado > /tmp/w3.log 2>&1 &
cd /home/claude/work/juez/repo; sleep 9
FIREBASE_PROJECT_ID=torneos-test ../../venv/bin/uvicorn andamio:app --port 9720 --log-level warning > /tmp/andamio.log 2>&1 & u=$!
sleep 4; timeout ${T:-85} ../../venv/bin/pytest -q -p no:cacheprovider -p contra_mezcla "$@" 2>&1 | tail -25; kill $u; pkill -f "port 9721"; grep -c "^ts 201\|ts 201" /tmp/w3.log; tail -3 /tmp/andamio.log
