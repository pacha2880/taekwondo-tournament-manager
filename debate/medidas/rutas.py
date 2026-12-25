import os

import sqlalchemy as sa


def routes(database_url: str) -> list[tuple[str, str, bool]]:
    engine = sa.create_engine(database_url)
    with engine.connect() as db:
        current = db.scalar(sa.text("select id from tournaments where status='IN_PROGRESS' order by id desc limit 1"))
        weighing = db.scalar(sa.text("select id from tournaments where name='Copa en pesaje' order by id desc limit 1"))
        biggest = db.scalar(sa.text("select category_id from brackets where tournament_id=:t order by size desc, id limit 1"), {"t": current})
        match = db.scalar(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.category_id=:c order by m.id limit 1"), {"c": biggest})
        club = db.scalar(sa.text("select a.club_id from matches m join athletes a on a.id=m.athlete_red_id where m.id=:m"), {"m": match})
        area = db.scalar(sa.text("select area_id from categories where id=:c"), {"c": biggest})
    return [
        ("salud", "/health", False),
        ("torneos", "/api/v1/tournaments", False),
        ("torneo", f"/api/v1/tournaments/{current}", False),
        ("categorías del torneo (242)", f"/api/v1/categories?tournament_id={current}", False),
        ("categorías con inscritos", f"/api/v1/categories?tournament_id={current}&has_registrants=true", False),
        ("categorías, todas (sin filtro)", "/api/v1/categories", False),
        ("llave más grande", f"/api/v1/categories/{biggest}/bracket", False),
        ("inscritos de una categoría", f"/api/v1/categories/{biggest}/registrants", False),
        ("podios", f"/api/v1/tournaments/{current}/podiums", False),
        ("ranking", f"/api/v1/tournaments/{current}/ranking", False),
        ("cola de un área", f"/api/v1/areas/{area}/queue", False),
        ("combates de un club", f"/api/v1/tournaments/{current}/clubs/{club}/matches", False),
        ("pantalla en vivo (en caché)", f"/api/v1/tournaments/{current}/live", False),
        ("atletas (admin)", "/api/v1/athletes", True),
        ("inscripciones del torneo (admin)", f"/api/v1/registrations?tournament_id={weighing}", True),
        ("inscripciones, todas (admin)", "/api/v1/registrations", True),
        ("atletas elegibles (admin)", f"/api/v1/categories/{biggest}/eligible-athletes", True),
        ("premiación (admin)", f"/api/v1/tournaments/{current}/awards", True),
    ]


DATABASE_URL = os.environ["DATABASE_URL"]
