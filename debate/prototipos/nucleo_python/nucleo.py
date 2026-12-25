from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing_extensions import assert_never


class Phase(Enum):
    PENDING = "p"
    CALLED = "c"
    READY = "r"


class Motive(Enum):
    WITHDRAWAL = "withdrawal"
    DISQUALIFICATION = "disqualification"


@dataclass(frozen=True)
class Pending: ...
@dataclass(frozen=True)
class NoContest: ...
@dataclass(frozen=True)
class Bye:
    winner: int
@dataclass(frozen=True)
class Fought:
    winner: int
@dataclass(frozen=True)
class AutomaticWalkover:
    winner: int
@dataclass(frozen=True)
class Abandoned:
    winner: int
    gone: int
    motive: Motive
@dataclass(frozen=True)
class Withdrawn:
    winner: int
    gone: int
    motive: Motive


Outcome = Pending | Bye | Fought | Abandoned | Withdrawn | AutomaticWalkover | NoContest
Points = tuple[int, int]
Medals = tuple[int | None, int | None, int | None]


class Rejection(Exception):
    pass


def winner_of(outcome: Outcome) -> int | None:
    match outcome:
        case Bye(w) | Fought(w) | AutomaticWalkover(w) | Abandoned(w) | Withdrawn(w):
            return w
        case Pending() | NoContest():
            return None
        case _:
            assert_never(outcome)


def gone_of(outcome: Outcome) -> int | None:
    match outcome:
        case Abandoned(_, gone) | Withdrawn(_, gone):
            return gone
        case Pending() | Bye() | Fought() | AutomaticWalkover() | NoContest():
            return None
        case _:
            assert_never(outcome)


@dataclass
class Fight:
    round: int
    slot: int
    red: int | None = None
    blue: int | None = None
    outcome: Outcome = field(default_factory=Pending)
    rounds: list[Points] = field(default_factory=list)
    phase: Phase = Phase.PENDING
    red_inspected: bool = False
    blue_inspected: bool = False
    finished_at: int | None = None

    def has(self, athlete: int) -> bool:
        return athlete in (self.red, self.blue)

    def sides(self) -> tuple[int, int]:
        if self.red is None or self.blue is None:
            raise Rejection("WithoutBothAthletes")
        return self.red, self.blue

    def round_winner(self, points: Points) -> int | None:
        return self.red if points[0] > points[1] else self.blue

    def wins(self) -> Points:
        red = sum(r > b for r, b in self.rounds)
        return red, len(self.rounds) - red

    def not_started(self) -> bool:
        return self.outcome == Pending() and not self.rounds

    def fought_loser(self) -> int | None:
        match self.outcome:
            case Fought(w) | Abandoned(w):
                return self.blue if self.red == w else self.red
            case Pending() | Bye() | Withdrawn() | AutomaticWalkover() | NoContest():
                return None
            case _:
                assert_never(self.outcome)

    def had_a_real_rival(self) -> bool:
        match self.outcome:
            case Fought() | Abandoned() | Withdrawn():
                return True
            case Pending() | Bye() | AutomaticWalkover() | NoContest():
                return False
            case _:
                assert_never(self.outcome)

    def require_not_started(self) -> None:
        if self.outcome != Pending():
            raise Rejection("AlreadyOver")
        if self.rounds:
            raise Rejection("HasRounds")

    def place(self, on_red: bool, athlete: int | None) -> None:
        if on_red:
            self.red = athlete
        else:
            self.blue = athlete


@dataclass
class Tree:
    size: int
    rounds_to_win: int
    matches: list[Fight]

    @classmethod
    def drawn(cls, slots: list[int | None], disqualified: set[int], rounds_to_win: int) -> Tree:
        size = len(slots)
        tree = cls(size, rounds_to_win, [Fight(r, s) for r in range(1, size.bit_length()) for s in range(size >> r)])
        for at in range(size // 2):
            first = tree.matches[at]
            first.red, first.blue = slots[2 * at], slots[2 * at + 1]
            sides = [a for a in (first.red, first.blue) if a is not None]
            fighters = [a for a in sides if a not in disqualified]
            if not fighters:
                first.outcome = NoContest()
            elif len(fighters) == 1:
                first.outcome = Bye(fighters[0]) if len(sides) == 1 else AutomaticWalkover(fighters[0])
            tree.advance(at)
        tree.resolve_pending_walkovers()
        return tree

    def next_of(self, at: int) -> tuple[Fight, bool] | None:
        m = self.matches[at]
        first_of_next_round = at - m.slot + (self.size >> m.round)
        if first_of_next_round >= len(self.matches):
            return None
        return self.matches[first_of_next_round + m.slot // 2], m.slot % 2 == 0

    def advance(self, at: int) -> None:
        winner, following = winner_of(self.matches[at].outcome), self.next_of(at)
        if winner is not None and following:
            following[0].place(following[1], winner)

    def origins(self, at: int) -> list[Fight]:
        m = self.matches[at]
        first = at - m.slot - (self.size >> (m.round - 1)) + 2 * m.slot
        return self.matches[first : first + 2]

    def resolve_pending_walkovers(self) -> None:
        for at in range(self.size // 2, len(self.matches)):
            origins = [o.outcome for o in self.origins(at)]
            if self.matches[at].outcome != Pending() or Pending() in origins:
                continue
            winners = [w for w in map(winner_of, origins) if w is not None]
            if len(winners) == 2:
                continue
            self.matches[at].outcome = AutomaticWalkover(winners[0]) if winners else NoContest()
            self.advance(at)

    def decided(self, wins: Points) -> bool:
        return max(wins) >= self.rounds_to_win

    def record_round(self, at: int, number: int, points: Points, now: int) -> None:
        m = self.matches[at]
        match m.outcome:
            case Pending():
                pass
            case Fought() | Abandoned():
                raise Rejection("AlreadyFinished")
            case Bye() | Withdrawn() | AutomaticWalkover() | NoContest():
                raise Rejection("NotFought")
            case _:
                assert_never(m.outcome)
        red, blue = m.sides()
        expected = len(m.rounds) + 1
        if number != expected:
            raise Rejection(f"RoundOutOfOrder {{ expected: {expected}, sent: {number} }}")
        if points[0] == points[1]:
            raise Rejection("TiedRound")
        m.rounds.append(points)
        wins = m.wins()
        if self.decided(wins):
            m.outcome, m.finished_at = Fought(red if wins[0] > wins[1] else blue), now
            self.advance(at)
            self.resolve_pending_walkovers()

    def forfeit(self, at: int, gone: int, motive: Motive, now: int) -> None:
        m = self.matches[at]
        if m.outcome != Pending():
            raise Rejection("ForfeitNotPending")
        red, blue = m.sides()
        if not m.has(gone):
            raise Rejection("NotASide")
        m.outcome = (Abandoned if m.rounds else Withdrawn)(blue if gone == red else red, gone, motive)
        m.finished_at = now
        self.advance(at)
        self.resolve_pending_walkovers()

    def undo_forfeit(self, at: int) -> None:
        m = self.matches[at]
        if gone_of(m.outcome) is None:
            raise Rejection("NothingToUndo")
        if self.decided(m.wins()):
            raise Rejection("RoundsAlreadyGiveTheWin")
        if following := self.next_of(at):
            nxt, on_red = following
            if not nxt.not_started():
                raise Rejection("NextMatchAlreadyResolved")
            nxt.phase, nxt.red_inspected, nxt.blue_inspected = Phase.PENDING, False, False
            nxt.place(on_red, None)
        m.outcome, m.finished_at = Pending(), None

    def call(self, at: int) -> None:
        m = self.matches[at]
        m.require_not_started()
        m.sides()
        if m.phase != Phase.PENDING:
            raise Rejection("AlreadyCalled")
        m.phase = Phase.CALLED

    def inspect(self, at: int, red: bool | None, blue: bool | None) -> None:
        m = self.matches[at]
        m.require_not_started()
        if m.phase == Phase.PENDING:
            raise Rejection("NotCalled")
        m.red_inspected = m.red_inspected if red is None else red
        m.blue_inspected = m.blue_inspected if blue is None else blue
        m.phase = Phase.READY if m.red_inspected and m.blue_inspected else Phase.CALLED

    def corrected_winner(self, at: int, rounds: list[Points], motive: Motive | None, sent: int | None) -> int:
        m = self.matches[at]
        red, blue = m.sides()
        wins, deciding = [0, 0], None
        for number, (r, b) in enumerate(rounds, start=1):
            if r == b:
                raise Rejection(f"TiedRoundNumber({number})")
            wins[r < b] += 1
            if deciding is None and max(wins) >= self.rounds_to_win:
                deciding = number
        if sent is not None and not m.has(sent):
            raise Rejection("WinnerIsNotASide")
        if motive is None:
            if deciding is None:
                raise Rejection(f"NobodyReaches({self.rounds_to_win})")
            if deciding != len(rounds):
                raise Rejection("DecidedEarlier")
            winner = red if wins[0] > wins[1] else blue
            if sent not in (None, winner):
                raise Rejection("WinnerDoesNotMatch")
            return winner
        if sent is None:
            raise Rejection("WinnerMissing")
        if wins[sent == red] >= self.rounds_to_win:
            raise Rejection("RoundsGiveTheOtherSide")
        return sent

    def correct(self, at: int, rounds: list[Points], motive: Motive | None, sent: int | None, now: int, window: int) -> None:
        m = self.matches[at]
        match m.outcome:
            case Fought(w) | Abandoned(w) | Withdrawn(w):
                previous = w
            case Pending() | Bye() | AutomaticWalkover() | NoContest():
                raise Rejection("NotCorrectable")
            case _:
                assert_never(m.outcome)
        if m.finished_at is None or now - m.finished_at > window:
            raise Rejection("WindowClosed")
        winner = self.corrected_winner(at, rounds, motive, sent)
        if winner != previous and (following := self.next_of(at)):
            nxt, on_red = following
            if not nxt.not_started():
                raise Rejection("NextMatchAlreadyFought")
            nxt.place(on_red, winner)
            if on_red:
                nxt.red_inspected = False
            else:
                nxt.blue_inspected = False
            if nxt.phase == Phase.READY:
                nxt.phase = Phase.CALLED
        red, blue = m.sides()
        gone = blue if winner == red else red
        m.rounds = list(rounds)
        if motive is None:
            m.outcome = Fought(winner)
        else:
            m.outcome = (Abandoned if rounds else Withdrawn)(winner, gone, motive)

    def medals(self) -> Medals:
        final = self.matches[-1]
        match final.outcome:
            case Fought(gold) | AutomaticWalkover(gold) | Abandoned(gold) | Withdrawn(gold):
                pass
            case Pending() | Bye() | NoContest():
                return None, None, None
            case _:
                assert_never(final.outcome)
        silver = gone_of(final.outcome) or final.fought_loser()
        if self.size < 4:
            return gold, silver, None
        semifinals = self.origins(len(self.matches) - 1)
        own = next(m for m in semifinals if winner_of(m.outcome) == gold)
        other = next(m for m in semifinals if m is not own)
        silver = silver or own.fought_loser() or gone_of(own.outcome)
        candidates = (own.fought_loser(), other.fought_loser(), gone_of(own.outcome), gone_of(other.outcome))
        return gold, silver, next((a for a in candidates if a not in (None, silver)), None)

    def champion_without_fight(self) -> bool:
        gold = self.medals()[0]
        return gold is not None and not any(m.has(gold) and m.had_a_real_rival() for m in self.matches)
