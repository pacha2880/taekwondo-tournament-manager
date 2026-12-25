. /home/claude/work/env.sh
export PYTHONDONTWRITEBYTECODE=1 DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@localhost:5433/tkd_b_test RUST=http://127.0.0.1:9355
SECRET_KEY=clave-de-prueba-solo-para-pytest-0123456789 RELOJ_DE_PRUEBA=1 /tmp/b-3/target/release/servidor 9355 & R=$!
cd /home/claude/taekwondo-tournament-manager
PYTHONPATH=/tmp/b-3 /home/claude/work/venv310/bin/python -m pytest -q -p no:cacheprovider -p rutas_a_rust "$@"
kill $R
