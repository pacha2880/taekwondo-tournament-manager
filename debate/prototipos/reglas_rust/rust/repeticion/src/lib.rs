use reglas::*;
use std::fmt::Write;

fn id(text: &str) -> Option<i32> { text.parse().ok() }

fn points(texts: &[&str]) -> Vec<Points> {
    texts.iter().map(|t| { let (r, b) = t.split_once('-').unwrap(); Points { red: r.parse().unwrap(), blue: b.parse().unwrap() } }).collect()
}

fn motive(text: &str) -> Motive { if text == "w" { Motive::Withdrawal } else { Motive::Disqualification } }

fn show(bracket: &Bracket, out: &mut String) {
    let o = |a: Option<i32>| a.map_or("-".into(), |a| a.to_string());
    for m in &bracket.matches {
        let (status, method) = match m.outcome {
            Outcome::Pending => ("pending", "-"),
            Outcome::Bye { .. } => ("bye", "-"),
            Outcome::Fought { .. } => ("finished", "points"),
            Outcome::Abandoned { motive, .. } => ("finished", if motive == Motive::Withdrawal { "withdrawal" } else { "disqualification" }),
            Outcome::Withdrawn { motive, .. } => ("walkover", if motive == Motive::Withdrawal { "withdrawal" } else { "disqualification" }),
            Outcome::AutomaticWalkover { .. } => ("walkover", "-"),
            Outcome::NoContest => ("no_contest", "-"),
        };
        let phase = match m.phase { Phase::Pending => "p", Phase::Called => "c", Phase::Ready => "r" };
        let rounds: Vec<_> = m.rounds.iter().map(|p| format!("{}-{}>{}", p.red, p.blue, o(m.round_winner(*p)))).collect();
        write!(out, "{},{},{status},{method},{},{},{phase}{}{},{},{}|", o(m.red), o(m.blue), o(m.outcome.winner()), o(m.outcome.gone()), m.red_inspected as u8,
            m.blue_inspected as u8, m.finished_at.map_or("-".into(), |t| t.to_string()), rounds.join("+")).unwrap();
    }
    let [g, s, b] = bracket.medals();
    write!(out, "{},{},{},{}", o(g), o(s), o(b), bracket.champion_without_fight() as u8).unwrap();
}

pub fn replay(line: &str) -> String {
    let parts: Vec<_> = line.trim().split(';').collect();
    let slots: Vec<_> = parts[0].split(',').map(id).collect();
    let disqualified: Vec<_> = parts[1].split(',').filter_map(id).collect();
    let mut bracket = Bracket::drawn(&slots, &disqualified, parts[2].parse().unwrap());
    let (mut out, mut now) = (String::new(), 0i64);
    show(&bracket, &mut out);
    for op in parts[3].split(' ').filter(|op| !op.is_empty()) {
        let w: Vec<_> = op.split(':').collect();
        let at = w[1].parse::<usize>().unwrap();
        let before = bracket.clone();
        let done = match w[0] {
            "T" => { now += 60 * at as i64; Ok(()) }
            "R" => bracket.record_round(at, w[2].parse().unwrap(), points(&w[3..4])[0], now),
            "F" => bracket.forfeit(at, w[2].parse().unwrap(), motive(w[3]), now),
            "U" => bracket.undo_forfeit(at),
            "L" => bracket.call(at),
            "I" => bracket.inspect(at, w[2].parse::<u8>().ok().map(|v| v == 1), w[3].parse::<u8>().ok().map(|v| v == 1)),
            "C" => {
                let rounds = w[4].split('+').filter(|t| !t.is_empty()).collect::<Vec<_>>();
                bracket.correct(at, points(&rounds), if w[2] == "p" { CorrectedMethod::Points } else { CorrectedMethod::Gone(motive(w[2])) }, id(w[3]), now, 1800)
            }
            _ => panic!("{op}"),
        };
        match done {
            Ok(()) => { out.push('#'); show(&bracket, &mut out); }
            Err(why) => { assert!(before == bracket, "rechazo que cambió algo"); write!(out, "#!{why:?}").unwrap(); }
        }
    }
    out
}

#[unsafe(no_mangle)]
pub extern "C" fn reserve(len: usize) -> *mut u8 { Vec::with_capacity(len).leak().as_mut_ptr() }

#[unsafe(no_mangle)]
pub unsafe extern "C" fn replay_at(at: *const u8, len: usize) -> *const u8 {
    let text = unsafe { std::str::from_utf8_unchecked(std::slice::from_raw_parts(at, len)) };
    let mut out = replay(text).into_bytes();
    out.push(0);
    out.leak().as_ptr()
}
