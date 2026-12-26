import json, random, sys
sys.path.insert(0, sys.argv[1])
from app.services.brackets import Participant, draw_first_round_slots

class Taped(random.Random):
    def __init__(self, seed):
        self.tape = None
        super().__init__(seed)
        self.tape = []
    def _randbelow(self, n):
        value = random.Random._randbelow_with_getrandbits(self, n)
        self.tape.append(["below", value, n]); return value
    def random(self):
        value = super().random(); self.tape.append(["unit", value]); return value

cases = random.Random(20261226)
with open("casos.jsonl", "w") as out:
    for seed in range(20000):
        n, clubs = cases.randint(2, cases.choice([4, 9, 33, 70])), cases.randint(1, 12)
        bad = cases.choice([0, 0, .1, .5, 1])
        people = [Participant(i + 1, cases.randint(1, clubs), cases.random() < bad) for i in range(n)]
        dice = Taped(seed)
        slots = draw_first_round_slots(people, rng=dice)
        out.write(json.dumps({"participants": [{"athlete": a, "club": c, "disqualified": d} for a, c, d in people], "tape": dice.tape, "slots": slots}) + "\n")
