pub type AthleteId = i32;
pub type Seconds = i64;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Side { Red, Blue }

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Motive { Withdrawal, Disqualification }

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Outcome {
    Pending,
    Bye { winner: AthleteId },
    Fought { winner: AthleteId },
    Abandoned { winner: AthleteId, gone: AthleteId, motive: Motive },
    Withdrawn { winner: AthleteId, gone: AthleteId, motive: Motive },
    AutomaticWalkover { winner: AthleteId },
    NoContest,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Phase { Pending, Called, Ready }

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Points { pub red: i32, pub blue: i32 }

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Match {
    pub round: u32,
    pub slot: usize,
    pub red: Option<AthleteId>,
    pub blue: Option<AthleteId>,
    pub outcome: Outcome,
    pub rounds: Vec<Points>,
    pub phase: Phase,
    pub red_inspected: bool,
    pub blue_inspected: bool,
    pub finished_at: Option<Seconds>,
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Bracket { pub size: usize, pub rounds_to_win: usize, pub matches: Vec<Match> }

#[derive(Clone, PartialEq, Eq, Debug)]
pub enum Rejection {
    AlreadyFinished, NotFought, WithoutBothAthletes, RoundOutOfOrder { expected: usize, sent: i32 }, TiedRound,
    ForfeitNotPending, NotASide, NothingToUndo, RoundsAlreadyGiveTheWin, NextMatchAlreadyResolved,
    AlreadyOver, HasRounds, AlreadyCalled, NotCalled,
    NotCorrectable, WindowClosed, TiedRoundNumber(usize), WinnerIsNotASide, NobodyReaches(usize), DecidedEarlier, WinnerDoesNotMatch, WinnerMissing,
    RoundsGiveTheOtherSide, NextMatchAlreadyFought,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum CorrectedMethod { Points, Gone(Motive) }

pub type Medals = [Option<AthleteId>; 3];

impl Outcome {
    pub fn winner(self) -> Option<AthleteId> {
        match self {
            Outcome::Bye { winner } | Outcome::Fought { winner } | Outcome::AutomaticWalkover { winner } => Some(winner),
            Outcome::Abandoned { winner, .. } | Outcome::Withdrawn { winner, .. } => Some(winner),
            Outcome::Pending | Outcome::NoContest => None,
        }
    }

    pub fn gone(self) -> Option<AthleteId> {
        match self {
            Outcome::Abandoned { gone, .. } | Outcome::Withdrawn { gone, .. } => Some(gone),
            Outcome::Pending | Outcome::Bye { .. } | Outcome::Fought { .. } | Outcome::AutomaticWalkover { .. } | Outcome::NoContest => None,
        }
    }
}

impl Match {
    pub fn has(&self, athlete: AthleteId) -> bool {
        self.red == Some(athlete) || self.blue == Some(athlete)
    }

    fn sides(&self) -> Option<(AthleteId, AthleteId)> {
        self.red.zip(self.blue)
    }

    pub fn round_winner(&self, points: Points) -> Option<AthleteId> {
        if points.red > points.blue { self.red } else { self.blue }
    }

    fn wins(&self) -> (usize, usize) {
        let red = self.rounds.iter().filter(|p| p.red > p.blue).count();
        (red, self.rounds.len() - red)
    }

    fn not_started(&self) -> bool {
        self.outcome == Outcome::Pending && self.rounds.is_empty()
    }

    fn fought_loser(&self) -> Option<AthleteId> {
        match self.outcome {
            Outcome::Fought { winner } | Outcome::Abandoned { winner, .. } => if self.red == Some(winner) { self.blue } else { self.red },
            Outcome::Pending | Outcome::Bye { .. } | Outcome::Withdrawn { .. } | Outcome::AutomaticWalkover { .. } | Outcome::NoContest => None,
        }
    }

    fn had_a_real_rival(&self) -> bool {
        match self.outcome {
            Outcome::Fought { .. } | Outcome::Abandoned { .. } | Outcome::Withdrawn { .. } => true,
            Outcome::Pending | Outcome::Bye { .. } | Outcome::AutomaticWalkover { .. } | Outcome::NoContest => false,
        }
    }

    fn require_not_started(&self) -> Result<(), Rejection> {
        if self.outcome != Outcome::Pending { return Err(Rejection::AlreadyOver); }
        if !self.rounds.is_empty() { return Err(Rejection::HasRounds); }
        Ok(())
    }

    fn place(&mut self, side: Side, athlete: Option<AthleteId>) {
        match side { Side::Red => self.red = athlete, Side::Blue => self.blue = athlete }
    }
}

impl Bracket {
    pub fn drawn(slots: &[Option<AthleteId>], disqualified: &[AthleteId], rounds_to_win: usize) -> Bracket {
        let size = slots.len();
        let matches = (1..=size.ilog2()).flat_map(|round| (0..size >> round).map(move |slot| Match {
            round, slot, red: None, blue: None, outcome: Outcome::Pending, rounds: vec![], phase: Phase::Pending, red_inspected: false, blue_inspected: false,
            finished_at: None,
        })).collect();
        let mut bracket = Bracket { size, rounds_to_win, matches };
        for at in 0..size / 2 {
            let (red, blue) = (slots[2 * at], slots[2 * at + 1]);
            let sides: Vec<_> = [red, blue].into_iter().flatten().collect();
            let fighters: Vec<_> = sides.iter().copied().filter(|a| !disqualified.contains(a)).collect();
            let first = &mut bracket.matches[at];
            (first.red, first.blue) = (red, blue);
            first.outcome = match fighters[..] {
                [] => Outcome::NoContest,
                [winner] if sides.len() == 1 => Outcome::Bye { winner },
                [winner] => Outcome::AutomaticWalkover { winner },
                _ => Outcome::Pending,
            };
            bracket.advance(at);
        }
        bracket.resolve_pending_walkovers();
        bracket
    }

    pub fn next_of(&self, at: usize) -> Option<(usize, Side)> {
        let Match { round, slot, .. } = self.matches[at];
        let first_of_next_round = at - slot + (self.size >> round);
        let side = if slot % 2 == 0 { Side::Red } else { Side::Blue };
        (first_of_next_round < self.matches.len()).then_some((first_of_next_round + slot / 2, side))
    }

    fn advance(&mut self, at: usize) {
        if let (Some(winner), Some((next, side))) = (self.matches[at].outcome.winner(), self.next_of(at)) {
            self.matches[next].place(side, Some(winner));
        }
    }

    fn resolve_pending_walkovers(&mut self) {
        for at in self.size / 2..self.matches.len() {
            if self.matches[at].outcome != Outcome::Pending { continue; }
            let Match { round, slot, .. } = self.matches[at];
            let first_origin = at - slot - (self.size >> (round - 1)) + 2 * slot;
            let origins = [self.matches[first_origin].outcome, self.matches[first_origin + 1].outcome];
            if origins.contains(&Outcome::Pending) { continue; }
            self.matches[at].outcome = match origins.map(Outcome::winner) {
                [Some(_), Some(_)] => continue,
                [Some(winner), None] | [None, Some(winner)] => Outcome::AutomaticWalkover { winner },
                [None, None] => Outcome::NoContest,
            };
            self.advance(at);
        }
    }

    pub fn record_round(&mut self, at: usize, number: i32, points: Points, now: Seconds) -> Result<(), Rejection> {
        let rounds_to_win = self.rounds_to_win;
        let current = &mut self.matches[at];
        match current.outcome {
            Outcome::Pending => {}
            Outcome::Fought { .. } | Outcome::Abandoned { .. } => return Err(Rejection::AlreadyFinished),
            Outcome::Bye { .. } | Outcome::Withdrawn { .. } | Outcome::AutomaticWalkover { .. } | Outcome::NoContest => return Err(Rejection::NotFought),
        }
        let (red, blue) = current.sides().ok_or(Rejection::WithoutBothAthletes)?;
        let expected = current.rounds.len() + 1;
        if number != expected as i32 { return Err(Rejection::RoundOutOfOrder { expected, sent: number }); }
        if points.red == points.blue { return Err(Rejection::TiedRound); }
        current.rounds.push(points);
        let (red_wins, blue_wins) = current.wins();
        if red_wins >= rounds_to_win || blue_wins >= rounds_to_win {
            current.outcome = Outcome::Fought { winner: if red_wins > blue_wins { red } else { blue } };
            current.finished_at = Some(now);
            self.advance(at);
            self.resolve_pending_walkovers();
        }
        Ok(())
    }

    pub fn forfeit(&mut self, at: usize, gone: AthleteId, motive: Motive, now: Seconds) -> Result<(), Rejection> {
        let current = &mut self.matches[at];
        if current.outcome != Outcome::Pending { return Err(Rejection::ForfeitNotPending); }
        let (red, blue) = current.sides().ok_or(Rejection::WithoutBothAthletes)?;
        if !current.has(gone) { return Err(Rejection::NotASide); }
        let winner = if gone == red { blue } else { red };
        current.outcome = if current.rounds.is_empty() { Outcome::Withdrawn { winner, gone, motive } } else { Outcome::Abandoned { winner, gone, motive } };
        current.finished_at = Some(now);
        self.advance(at);
        self.resolve_pending_walkovers();
        Ok(())
    }

    pub fn undo_forfeit(&mut self, at: usize) -> Result<(), Rejection> {
        let current = &self.matches[at];
        if current.outcome.gone().is_none() { return Err(Rejection::NothingToUndo); }
        let (red_wins, blue_wins) = current.wins();
        if red_wins >= self.rounds_to_win || blue_wins >= self.rounds_to_win { return Err(Rejection::RoundsAlreadyGiveTheWin); }
        if let Some((next, side)) = self.next_of(at) {
            let following = &mut self.matches[next];
            if !following.not_started() { return Err(Rejection::NextMatchAlreadyResolved); }
            (following.phase, following.red_inspected, following.blue_inspected) = (Phase::Pending, false, false);
            following.place(side, None);
        }
        let current = &mut self.matches[at];
        (current.outcome, current.finished_at) = (Outcome::Pending, None);
        Ok(())
    }

    pub fn call(&mut self, at: usize) -> Result<(), Rejection> {
        let current = &mut self.matches[at];
        current.require_not_started()?;
        current.sides().ok_or(Rejection::WithoutBothAthletes)?;
        if current.phase != Phase::Pending { return Err(Rejection::AlreadyCalled); }
        current.phase = Phase::Called;
        Ok(())
    }

    pub fn inspect(&mut self, at: usize, red: Option<bool>, blue: Option<bool>) -> Result<(), Rejection> {
        let current = &mut self.matches[at];
        current.require_not_started()?;
        if current.phase == Phase::Pending { return Err(Rejection::NotCalled); }
        current.red_inspected = red.unwrap_or(current.red_inspected);
        current.blue_inspected = blue.unwrap_or(current.blue_inspected);
        current.phase = if current.red_inspected && current.blue_inspected { Phase::Ready } else { Phase::Called };
        Ok(())
    }

    fn corrected_winner(&self, at: usize, rounds: &[Points], method: CorrectedMethod, sent: Option<AthleteId>) -> Result<AthleteId, Rejection> {
        let current = &self.matches[at];
        let (red, blue) = current.sides().ok_or(Rejection::WithoutBothAthletes)?;
        let (mut red_wins, mut blue_wins, mut deciding) = (0, 0, None);
        for (index, points) in rounds.iter().enumerate() {
            if points.red == points.blue { return Err(Rejection::TiedRoundNumber(index + 1)); }
            if points.red > points.blue { red_wins += 1 } else { blue_wins += 1 }
            if red_wins >= self.rounds_to_win || blue_wins >= self.rounds_to_win { deciding = deciding.or(Some(index + 1)); }
        }
        if sent.is_some_and(|winner| !current.has(winner)) { return Err(Rejection::WinnerIsNotASide); }
        match method {
            CorrectedMethod::Points => {
                let deciding = deciding.ok_or(Rejection::NobodyReaches(self.rounds_to_win))?;
                if deciding != rounds.len() { return Err(Rejection::DecidedEarlier); }
                let winner = if red_wins > blue_wins { red } else { blue };
                if sent.is_some_and(|sent| sent != winner) { return Err(Rejection::WinnerDoesNotMatch); }
                Ok(winner)
            }
            CorrectedMethod::Gone(_) => {
                let winner = sent.ok_or(Rejection::WinnerMissing)?;
                let loser_wins = if winner == red { blue_wins } else { red_wins };
                if loser_wins >= self.rounds_to_win { return Err(Rejection::RoundsGiveTheOtherSide); }
                Ok(winner)
            }
        }
    }

    pub fn correct(&mut self, at: usize, rounds: Vec<Points>, method: CorrectedMethod, sent: Option<AthleteId>, now: Seconds, window: Seconds) -> Result<(), Rejection> {
        let previous = match self.matches[at].outcome {
            Outcome::Fought { winner } | Outcome::Abandoned { winner, .. } | Outcome::Withdrawn { winner, .. } => winner,
            Outcome::Pending | Outcome::Bye { .. } | Outcome::AutomaticWalkover { .. } | Outcome::NoContest => return Err(Rejection::NotCorrectable),
        };
        if self.matches[at].finished_at.is_none_or(|finished| now - finished > window) { return Err(Rejection::WindowClosed); }
        let winner = self.corrected_winner(at, &rounds, method, sent)?;
        if winner != previous && let Some((next, side)) = self.next_of(at) {
            let following = &mut self.matches[next];
            if !following.not_started() { return Err(Rejection::NextMatchAlreadyFought); }
            following.place(side, Some(winner));
            match side { Side::Red => following.red_inspected = false, Side::Blue => following.blue_inspected = false }
            if following.phase == Phase::Ready { following.phase = Phase::Called; }
        }
        let current = &mut self.matches[at];
        let gone = if current.red == Some(winner) { current.blue } else { current.red };
        current.outcome = match (method, gone) {
            (CorrectedMethod::Gone(motive), Some(gone)) if rounds.is_empty() => Outcome::Withdrawn { winner, gone, motive },
            (CorrectedMethod::Gone(motive), Some(gone)) => Outcome::Abandoned { winner, gone, motive },
            _ => Outcome::Fought { winner },
        };
        current.rounds = rounds;
        Ok(())
    }

    pub fn medals(&self) -> Medals {
        let last = self.matches.len() - 1;
        let decided = &self.matches[last];
        let gold = match decided.outcome {
            Outcome::Fought { winner } | Outcome::Abandoned { winner, .. } | Outcome::Withdrawn { winner, .. } | Outcome::AutomaticWalkover { winner } => winner,
            Outcome::Pending | Outcome::Bye { .. } | Outcome::NoContest => return [None; 3],
        };
        let silver = decided.outcome.gone().or(decided.fought_loser());
        if self.size < 4 { return [Some(gold), silver, None]; }
        let semifinals = [&self.matches[last - 2], &self.matches[last - 1]];
        let [own, other] = if semifinals[0].outcome.winner() == Some(gold) { semifinals } else { [semifinals[1], semifinals[0]] };
        let silver = silver.or(own.fought_loser()).or(own.outcome.gone());
        let bronze = [own.fought_loser(), other.fought_loser(), own.outcome.gone(), other.outcome.gone()].into_iter().flatten().find(|&a| Some(a) != silver);
        [Some(gold), silver, bronze]
    }

    pub fn champion_without_fight(&self) -> bool {
        self.medals()[0].is_some_and(|gold| !self.matches.iter().any(|m| m.has(gold) && m.had_a_real_rival()))
    }
}
