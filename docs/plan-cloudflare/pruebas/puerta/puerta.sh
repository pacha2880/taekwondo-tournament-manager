#!/bin/bash
i=$1; mode=$2; shift 2
export PGPASSWORD=taekwondo DOUBLE_KEY=/home/claude/work/juez/k.pem SECRET_KEY=clave-de-prueba-solo-para-pytest-0123456789 CLOSING_EMAILS_WATCHER=off
export DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@127.0.0.1:5433/j${i}_test JUEZ_URL=http://127.0.0.1:91$i
psql -q -h 127.0.0.1 -p 5433 -U taekwondo tkd -c "drop database if exists j${i}_test" -c "create database j${i}_test" 2>/dev/null
P=postgresql://taekwondo:taekwondo@127.0.0.1:5433/j${i}_test?sslmode=disable
(cd repo; FIREBASE_PROJECT_ID=torneos-test exec ../../venv/bin/uvicorn externo:app --port 90$i --log-level warning > ../srv$i.log 2>&1) & s=$!
if [ $mode = node ]; then (cd ../ts; DB_URL=$P ORIGIN=http://127.0.0.1:90$i PORT=91$i exec node --import tsx src/nodo.ts > ../juez/ts$i.log 2>&1) & t=$!
else (cd ../ts; sed "s#src/index.ts#src/puerta.ts#; s#medida-local-solo-para-la-prueba-0123456789#$SECRET_KEY\",\"ORIGIN\":\"http://127.0.0.1:90$i#; s#5433/tkd_t2#5433/j${i}_test#" wrangler.jsonc > w$i.jsonc; WRANGLER_SEND_METRICS=false CI=1 exec npx wrangler dev -c w$i.jsonc --port 91$i --inspector-port 92$i --persist-to /tmp/w$i > ../juez/ts$i.log 2>&1) & t=$!; fi
for n in $(seq 100); do curl -sf $JUEZ_URL/health >/dev/null && break; sleep .3; done
curl -s -i -X POST $JUEZ_URL/api/v1/matches/1/rounds | head -20 > ../juez/toca$i.txt
cd repo; timeout 75 ../../venv/bin/pytest -q -p no:cacheprovider "$@" > ../out$i.txt 2>&1
kill $s $t; pkill -P $t
