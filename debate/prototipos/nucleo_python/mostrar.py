import copy, sys
from nucleo import *

def o(v): return "-" if v is None else str(v)
def pt(t): r, b = t.split("-"); return int(r), int(b)
def num(t): return None if t == "-" else int(t)
MOT = {"p": None, "w": Motive.WITHDRAWAL, "d": Motive.DISQUALIFICATION}
BIT = {"0": False, "1": True}
def show(t):
    out = []
    for m in t.matches:
        match m.outcome:
            case Pending(): st, me = "pending", "-"
            case Bye(): st, me = "bye", "-"
            case Fought(): st, me = "finished", "points"
            case Abandoned(_, _, x): st, me = "finished", x.value
            case Withdrawn(_, _, x): st, me = "walkover", x.value
            case AutomaticWalkover(): st, me = "walkover", "-"
            case NoContest(): st, me = "no_contest", "-"
            case _: assert_never(m.outcome)
        out.append(f"{o(m.red)},{o(m.blue)},{st},{me},{o(winner_of(m.outcome))},{o(gone_of(m.outcome))},{m.phase.value}{int(m.red_inspected)}{int(m.blue_inspected)},{o(m.finished_at)},"
                   + "+".join(f"{r}-{b}>{o(m.round_winner((r, b)))}" for r, b in m.rounds) + "|")
    return "".join(out) + ",".join(map(o, t.medals())) + f",{int(t.champion_without_fight())}"
def replay(line):
    slots, dq, rtw, ops = line.strip("\n").split(";")
    t = Tree.drawn([num(x) for x in slots.split(",")], {int(x) for x in dq.split(",") if x}, int(rtw)); out, now = show(t), 0
    for op in ops.split():
        w = op.split(":"); at = int(w[1])
        before = copy.deepcopy(t)
        try:
            match w[0]:
                case "T": now += 60 * at
                case "R": t.record_round(at, int(w[2]), pt(w[3]), now)
                case "F": t.forfeit(at, int(w[2]), MOT[w[3]], now)
                case "U": t.undo_forfeit(at)
                case "L": t.call(at)
                case "I": t.inspect(at, BIT.get(w[2]), BIT.get(w[3]))
                case "C": t.correct(at, [pt(x) for x in w[4].split("+") if x], MOT[w[2]], num(w[3]), now, 1800)
            out += "#" + show(t)
        except Rejection as e:
            assert before == t, "rechazo que cambió algo"
            out += "#!" + str(e)
    return out
for l in sys.stdin: print(replay(l))
