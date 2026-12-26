#!/bin/bash
i=$1; shift
export PGPASSWORD=taekwondo DOUBLE_KEY=/home/claude/work/juez/k.pem SECRET_KEY=clave-de-prueba-solo-para-pytest-0123456789 CLOSING_EMAILS_WATCHER=off
export DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@127.0.0.1:5433/j${i}_test JUEZ_URL=http://127.0.0.1:90$i
psql -q -h 127.0.0.1 -p 5433 -U taekwondo tkd -c "drop database if exists j${i}_test" -c "create database j${i}_test" 2>/dev/null
cd /home/claude/work/juez/repo
FIREBASE_PROJECT_ID=torneos-test ../../venv/bin/uvicorn externo:app --port 90$i --log-level warning > ../srv$i.log 2>&1 &
s=$!
for n in $(seq 60); do curl -sf $JUEZ_URL/health >/dev/null && break; sleep .3; done
timeout 70 ../../venv/bin/pytest -q -p no:cacheprovider "$@" > ../out$i.txt 2>&1
kill $s
