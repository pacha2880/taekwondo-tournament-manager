import itertools, os, random, subprocess, sys, time
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.environ.get("APP", "/home/claude/taekwondo-tournament-manager"))
os.environ.setdefault("SECRET_KEY", "medida-local-solo-para-la-prueba-0123456789")
from fastapi import HTTPException
from app import clock, models as m
from app.schemas.matches import ForfeitCreate, MatchCorrectionCreate, MatchInspectionUpdate, RoundScoreCreate
from app.services import brackets, corrections, results, scoring

PESOS = [int(x) for x in os.environ.get("PESOS", "50,8,8,6,8,14,3").split(",")]
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
NOW = [0]
clock.utc_now = lambda: T0 + timedelta(seconds=NOW[0])
WHY = {
 "El combate ya está finalizado": "AlreadyFinished", "Este combate no se pelea": "NotFought", "El combate todavía no tiene ambos atletas definidos": "WithoutBothAthletes",
 "El round que sigue es el": "RoundOutOfOrder", "Un round no puede terminar en empate": "TiedRound", "Solo se puede registrar el retiro en": "ForfeitNotPending",
 "El atleta no es uno": "NotASide", "Este combate no tiene un retiro": "NothingToUndo", "Los rounds cargados ya le dan": "RoundsAlreadyGiveTheWin",
 "El ganador ya avanzó": "NextMatchAlreadyResolved", "El combate ya terminó:": "AlreadyOver", "El combate ya tiene rounds": "HasRounds", "El combate ya fue llamado": "AlreadyCalled",
 "El combate no fue llamado": "NotCalled", "Solo se corrige": "NotCorrectable", "Pasó el plazo": "WindowClosed", "El ganador no es uno": "WinnerIsNotASide", "Ningún lado llega": "NobodyReaches",
 "El combate ya estaba decidido": "DecidedEarlier", "El ganador enviado no": "WinnerDoesNotMatch", "Falta el ganador": "WinnerMissing", "Los rounds ya le dan la victoria por puntos al otro": "RoundsGiveTheOtherSide",
 "El combate siguiente ya se peleó": "NextMatchAlreadyFought",
}

def why(e, op):
    d = e.detail
    if d.startswith("El round ") and d.endswith("no puede terminar en empate"): return f"TiedRoundNumber({d.split()[2]})"
    name = next(v for k, v in WHY.items() if d.startswith(k))
    if name == "RoundOutOfOrder": return f"RoundOutOfOrder {{ expected: {d.split()[6].rstrip(',')}, sent: {op[2]} }}"
    if name == "NobodyReaches": return f"NobodyReaches({d.split()[4]})"
    return name

class Rows(list):
    def all(self): return self

class Memory:
    def __init__(self, rounds_to_win):
        self.tournament = m.Tournament(id=1, stored_status=m.TournamentStatus.IN_PROGRESS, correction_window_minutes=30)
        self.category = m.Category(id=1, rounds_to_win=rounds_to_win)
        self.matches = []; self.new = []
    def add(self, row):
        if isinstance(row, m.RoundScore): self.matches[row.match_id].round_scores.append(row)
        elif isinstance(row, m.Bracket): row.id = 1; self.bracket = row; row.tournament = self.tournament; row.category = self.category
        elif not isinstance(row, m.MatchCorrection): raise TypeError(row)
    def add_all(self, rows):
        for row in rows:
            row.id = len(self.matches); row.stored_phase = m.MatchPhase.PENDING; row.red_inspected = row.blue_inspected = False
            self.matches.append(row); self.bracket.matches.append(row)
    def flush(self): pass
    def get(self, model, key, **_): return self.matches[key] if model is m.Match else self.tournament
    def scalars(self, _): return Rows(self.matches)
    def scalar(self, statement):
        p = statement.compile().params
        rounds = self.matches[p["match_id_1"]].round_scores
        return sum(1 for r in rounds if r.round_winner_id == p["round_winner_id_1"]) if "round_winner_id_1" in p else len(rounds)

o = lambda v: "-" if v is None else str(v)
def show(db):
    text = []
    for x in db.matches:
        rounds = "+".join(f"{r.red_points}-{r.blue_points}>{o(r.round_winner_id)}" for r in sorted(x.round_scores, key=lambda r: r.round_number))
        at = "-" if x.finished_at is None else int((x.finished_at - T0.replace(tzinfo=None)).total_seconds())
        text.append(f"{o(x.athlete_red_id)},{o(x.athlete_blue_id)},{x.status.value},{x.win_method.value if x.win_method else '-'},{o(x.winner_id)},{o(x.forfeited_athlete_id)},"
                    f"{x.stored_phase.value[0]}{int(x.red_inspected)}{int(x.blue_inspected)},{at},{rounds}|")
    medals = results._bracket_medals(db.bracket)
    return "".join(text) + ",".join(map(o, medals)) + f",{int(medals[0] is not None and not results._had_a_real_rival(db.bracket, medals[0]))}"

def points(t): r, b = t.split("-"); return {"red_points": int(r), "blue_points": int(b)}
METHOD = {"p": "points", "w": "withdrawal", "d": "disqualification"}
def start(slots, dq, rtw):
    NOW[0] = 0
    db = Memory(rtw)
    brackets.draw_first_round_slots = lambda participants, rng=None: slots
    brackets._build_bracket(db, [brackets.Participant(a, 1, a in dq) for a in slots if a], None, tournament_id=1)
    db.bracket.tournament_id = 1
    return db

def apply(db, op):
    w = op.split(":"); at = int(w[1])
    try:
        if w[0] == "T": NOW[0] += 60 * at
        elif w[0] == "R": scoring.record_round(db, at, RoundScoreCreate.model_construct(round_number=int(w[2]), **points(w[3])), "x")
        elif w[0] == "F": scoring.record_forfeit(db, at, ForfeitCreate(athlete_id=int(w[2]), win_method=METHOD[w[3]]), "x")
        elif w[0] == "U": scoring.undo_forfeit(db, at)
        elif w[0] == "L": scoring.call_match(db, at)
        elif w[0] == "I": scoring.set_inspection(db, at, MatchInspectionUpdate(red_inspected={"0": False, "1": True}.get(w[2]), blue_inspected={"0": False, "1": True}.get(w[3])))
        elif w[0] == "C": corrections.correct_match(db, at, MatchCorrectionCreate(round_scores=[points(t) for t in w[4].split("+") if t], win_method=METHOD[w[2]], winner_id=None if w[3] == "-" else int(w[3])), "x")
        return "#" + show(db)
    except HTTPException as e:
        return "#!" + why(e, w)

def header(slots, dq, rtw): return f"{','.join(map(o, slots))};{','.join(map(str, sorted(dq)))};{rtw};"
def patterns(size):
    for empties in itertools.product([0, 1], repeat=size // 2):
        n = size - sum(empties)
        if n < 2 or not n > size // 2: continue
        ids = iter(range(1, n + 1))
        yield [s for e in empties for s in ((next(ids), None) if e else (next(ids), next(ids)))], n

OUT = [["R:{i}:1:5-3", "R:{i}:2:5-3"], ["R:{i}:1:3-5", "R:{i}:2:3-5"], ["F:{i}:{r}:w"], ["F:{i}:{b}:d"], ["R:{i}:1:5-3", "F:{i}:{r}:d"], ["R:{i}:1:5-3", "F:{i}:{b}:w"]]
def every(size):
    for slots, n in patterns(size):
        for dq in itertools.product([0, 1], repeat=n):
            dq = {i + 1 for i, d in enumerate(dq) if d}
            stack = [()]
            while stack:
                choice = stack.pop()
                db = start(slots, dq, 2); text = show(db); ops = []
                for c in choice:
                    x = next(x for x in db.matches if x.status == m.MatchStatus.PENDING)
                    for t in OUT[c]:
                        op = t.format(i=x.id, r=x.athlete_red_id, b=x.athlete_blue_id); ops.append(op); text += apply(db, op)
                if any(x.status == m.MatchStatus.PENDING for x in db.matches): stack += [choice + (c,) for c in range(6)]
                else: yield header(slots, dq, 2) + " ".join(ops), text

def chance(size, rng):
    slots, n = rng.choice(list(patterns(size)) if size < 16 else [CACHE16[rng.randrange(len(CACHE16))]])
    dq = {i for i in range(1, n + 1) if rng.random() < 0.15}; rtw = rng.choice([1, 2, 2, 2, 3])
    db = start(slots, dq, rtw); text = show(db); ops = []
    for _ in range(rng.randrange(4, size * 5)):
        ready = [x for x in db.matches if x.status == m.MatchStatus.PENDING and x.has_both_athletes]
        done = [x for x in db.matches if x.status in (m.MatchStatus.FINISHED, m.MatchStatus.WALKOVER)]
        kind = rng.choices("RFULICT", PESOS)[0]
        pool = (ready if kind in "RFLI" else done) if rng.random() < 0.93 else db.matches
        x = rng.choice(pool or db.matches); i = x.id
        side = lambda: rng.choice([x.athlete_red_id, x.athlete_blue_id]) or 1
        pt = lambda: (lambda a, b: f"{a}-{b}")(rng.randint(0, 5), rng.randint(0, 5))
        if kind == "R": op = f"R:{i}:{len(x.round_scores) + 1 if rng.random() < .95 else rng.randint(1, 4)}:{pt()}"
        elif kind == "F": op = f"F:{i}:{side() if rng.random() < .95 else 99}:{rng.choice('wd')}"
        elif kind in "UL": op = f"{kind}:{i}"
        elif kind == "I": op = f"I:{i}:{rng.choice('01-')}:{rng.choice('11-')}"
        elif kind == "T": op = f"T:{rng.randint(1, 20)}"
        else: op = f"C:{i}:{rng.choice('pppwd')}:{rng.choice([side(), side(), '-', 99])}:{'+'.join(rng.choice(['5-3', '3-5', pt()]) for _ in range(rng.randint(0, 4)))}"
        ops.append(op); text += apply(db, op)
    return header(slots, dq, rtw) + " ".join(ops), text

if __name__ == "__main__":
    CACHE16 = list(patterns(16))
    kind, size, amount, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    rng = random.Random(seed); t = time.time()
    cases = list(every(size)) if kind == "todo" else [chance(size, rng) for _ in range(amount)]
    py = time.time() - t; t = time.time()
    got = subprocess.run([os.environ.get("REPETICION", "/tmp/b-2/target/release/repeticion")], input="\n".join(c for c, _ in cases) + "\n", capture_output=True, text=True, check=True).stdout.splitlines()
    ru = time.time() - t
    assert len(got) == len(cases)
    bad = [(c, w, g) for (c, w), g in zip(cases, got) if w != g]
    steps = sum(w.count("#") for _, w in cases); no = sum(w.count("#!") for _, w in cases)
    final = {w.rsplit("|", 1)[1] for _, w in cases}
    print(f"{kind} llave de {size}: {len(cases)} torneos, {steps} acciones ({no} rechazos), {len(bad)} distintos; Python {py:.1f} s, Rust {ru:.2f} s")
    if len(sys.argv) > 5: open(sys.argv[5], "w").writelines(f"{c}\t{w}\n" for c, w in cases)
    for c, w, g in bad[:2]:
        print(c)
        for a, b in zip(w.split("#"), g.split("#")):
            if a != b: print(" py", a, "\n ru", b); break
