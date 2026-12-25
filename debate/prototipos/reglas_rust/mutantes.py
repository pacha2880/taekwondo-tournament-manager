import subprocess, pathlib, os
f = pathlib.Path("/tmp/b-2/mut/reglas/src/lib.rs"); src = f.read_text()
M = [("bronce: el retirado antes que el que peleó", "[own.fought_loser(), other.fought_loser(), own.outcome.gone(), other.outcome.gone()]", "[own.fought_loser(), own.outcome.gone(), other.fought_loser(), other.outcome.gone()]"),
("bronce: primero la otra semifinal", "[own.fought_loser(), other.fought_loser(),", "[other.fought_loser(), own.fought_loser(),"),
("sin plata por retiro ante el campeón", ".or(own.outcome.gone());\n        let bronze", ";\n        let bronze"),
("un retiro no cuenta como rival", "Outcome::Fought { .. } | Outcome::Abandoned { .. } | Outcome::Withdrawn { .. } => true,\n            Outcome::Pending", "Outcome::Fought { .. } | Outcome::Abandoned { .. } => true,\n            Outcome::Withdrawn { .. } | Outcome::Pending"),
("el abandono con rounds no es perder peleando", "Outcome::Fought { winner } | Outcome::Abandoned { winner, .. } => if", "Outcome::Fought { winner } => if"),
("deshacer no limpia la inspección", "(Phase::Pending, false, false);\n            following.place", "(Phase::Pending, following.red_inspected, false);\n            following.place"),
("corregir no baja de ready a called", "if following.phase == Phase::Ready { following.phase = Phase::Called; }", ""),
("plazo con >= en lugar de >", "now - finished > window", "now - finished >= window")]
env = {**os.environ, "CARGO_TARGET_DIR": "/tmp/b-2/target_mut", "REPETICION": "/tmp/b-2/target_mut/release/repeticion"}
for name, a, b in [x for x in M if "deshacer" in x[0]]:
    assert a in src, name
    text = src.replace(a, b, 1); 
    if "no cuenta" in b: pass
    f.write_text(text)
    r = subprocess.run(["cargo", "build", "--release", "-j2", "-p", "repeticion"], cwd="/tmp/b-2/mut", env=env, capture_output=True, text=True)
    if r.returncode: print(name, "| NO COMPILA:", next(l for l in r.stderr.splitlines() if l.startswith("error"))); continue
    out = [subprocess.run(["/home/claude/work/venv310/bin/python", "repite.py", *args], cwd="/tmp/b-2/py", env=env, capture_output=True, text=True).stdout.splitlines()[0] for args in (["azar", "4", "6000", "5"],)]
    print(name, "|", " | ".join(o.split(", ")[2].split(";")[0] for o in out))
