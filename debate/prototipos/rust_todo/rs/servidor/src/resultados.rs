use std::{cmp::Reverse, collections::{BTreeMap, HashMap}};

use chrono::NaiveDateTime;
use reglas::{Bracket, Match, Medals, Motive, Outcome, Phase};
use serde::Serialize;
use sqlx::PgConnection;

use crate::{acceso::{Tournament, visible_tournament}, falla::{Fault, refuse}};

#[derive(Serialize, Clone)]
pub struct PodiumAthleteRead { id: i32, name: String, club_id: i32, club_name: String }
#[derive(Serialize)]
pub struct CategoryPodiumRead { category_id: i32, category_name: String, gold: Option<PodiumAthleteRead>, silver: Option<PodiumAthleteRead>, bronze: Option<PodiumAthleteRead>, without_fight: bool }
#[derive(Serialize)]
pub struct ClubRankingRead { club_id: i32, club_name: String, points: i32, gold: i32, silver: i32, bronze: i32, without_fight: i32, festival: i32 }

struct Entrant { athlete_id: i32, score: Option<f64>, disqualified: bool }
enum Kind { Festival, Poomsae { minimums: [Option<f64>; 3] }, Sparring(Option<Bracket>) }
struct Category { id: i32, name: String, kind: Kind, entrants: Vec<Entrant> }

fn outcome(status: &str, winner: Option<i32>, gone: Option<i32>, method: Option<&str>) -> Result<Outcome, Fault> {
    let motive = if method == Some("DISQUALIFICATION") { Motive::Disqualification } else { Motive::Withdrawal };
    Ok(match (status, winner, gone) {
        ("PENDING", None, None) => Outcome::Pending,
        ("NO_CONTEST", None, None) => Outcome::NoContest,
        ("BYE", Some(winner), None) => Outcome::Bye { winner },
        ("FINISHED", Some(winner), None) => Outcome::Fought { winner },
        ("FINISHED", Some(winner), Some(gone)) => Outcome::Abandoned { winner, gone, motive },
        ("WALKOVER", Some(winner), Some(gone)) => Outcome::Withdrawn { winner, gone, motive },
        ("WALKOVER", Some(winner), None) => Outcome::AutomaticWalkover { winner },
        impossible => return Err(Fault::Broken(format!("combate imposible: {impossible:?}"))),
    })
}

fn full_name(is_poomsae: bool, group: Option<&str>, age: &str, gender: &str, weight: &str) -> String {
    let gender = if gender == "MALE" { "Masculino" } else { "Femenino" };
    let parts = if is_poomsae { ["Poomsae", group.unwrap_or(""), age, gender] } else { [group.unwrap_or(""), age, gender, weight] };
    parts.into_iter().filter(|part| !part.is_empty()).collect::<Vec<_>>().join(" · ")
}

async fn categories_of(db: &mut PgConnection, tournament_id: i32) -> Result<Vec<Category>, Fault> {
    let mut brackets: HashMap<i32, Bracket> = HashMap::new();
    for m in sqlx::query!(
        r#"select b.category_id as "category_id!", b.size, m.round_number, m.slot, m.athlete_red_id, m.athlete_blue_id, m.winner_id, m.forfeited_athlete_id, m.status::text as "status!", m.win_method::text as win_method
           from brackets b join matches m on m.bracket_id=b.id where b.tournament_id=$1 and b.category_id is not null order by m.bracket_id, m.round_number, m.slot"#, tournament_id
    ).fetch_all(&mut *db).await? {
        brackets.entry(m.category_id).or_insert_with(|| Bracket { size: m.size as usize, rounds_to_win: 0, matches: vec![] }).matches.push(Match {
            round: m.round_number as u32, slot: m.slot as usize, red: m.athlete_red_id, blue: m.athlete_blue_id,
            outcome: outcome(&m.status, m.winner_id, m.forfeited_athlete_id, m.win_method.as_deref())?,
            rounds: vec![], phase: Phase::Pending, red_inspected: false, blue_inspected: false, finished_at: None,
        });
    }
    let mut entrants: HashMap<i32, Vec<Entrant>> = HashMap::new();
    for r in sqlx::query!(
        r#"select r.category_id, r.athlete_id, r.weigh_in_status in ('DISQUALIFIED','NO_SHOW') as "disqualified!", s.score::float8 as "score?"
           from registrations r join categories c on c.id=r.category_id left join poomsae_scores s on s.registration_id=r.id where c.tournament_id=$1 order by r.id"#, tournament_id
    ).fetch_all(&mut *db).await? {
        entrants.entry(r.category_id).or_default().push(Entrant { athlete_id: r.athlete_id, score: r.score, disqualified: r.disqualified });
    }
    let rows = sqlx::query!(
        r#"select c.id, c.discipline='POOMSAE' as "is_poomsae!", d.position=0 as "is_festival!", c.gender::text as "gender!", c.age_label, c.weight_label, g.name as "group_name?",
                  g.poomsae_min_gold::float8 as gold, g.poomsae_min_silver::float8 as silver, g.poomsae_min_bronze::float8 as bronze
           from categories c join age_divisions d on d.id=c.age_division_id left join grade_groups g on g.id=c.grade_group_id where c.tournament_id=$1 order by c.id"#, tournament_id
    ).fetch_all(db).await?;
    Ok(rows.into_iter().map(|c| Category {
        id: c.id, name: full_name(c.is_poomsae, c.group_name.as_deref(), &c.age_label, &c.gender, &c.weight_label),
        kind: if c.is_festival { Kind::Festival } else if c.is_poomsae { Kind::Poomsae { minimums: [c.gold, c.silver, c.bronze] } } else { Kind::Sparring(brackets.remove(&c.id)) },
        entrants: entrants.remove(&c.id).unwrap_or_default(),
    }).collect())
}

fn poomsae_medals(entrants: &[Entrant], minimums: [Option<f64>; 3]) -> Medals {
    if let [only] = entrants {
        let earned = only.score.and_then(|score| minimums.iter().position(|minimum| minimum.is_none_or(|minimum| score >= minimum)));
        return std::array::from_fn(|place| (Some(place) == earned).then_some(only.athlete_id));
    }
    let mut scored: Vec<_> = entrants.iter().filter_map(|e| Some((e.score?, e.athlete_id))).collect();
    scored.sort_by(|a, b| b.0.total_cmp(&a.0));
    std::array::from_fn(|place| scored.get(place).map(|&(_, athlete)| athlete))
}

impl Category {
    fn medals(&self) -> (Medals, bool) {
        match &self.kind {
            Kind::Festival => ([None; 3], false),
            Kind::Poomsae { minimums } => (poomsae_medals(&self.entrants, *minimums), false),
            Kind::Sparring(Some(bracket)) => (bracket.medals(), bracket.champion_without_fight()),
            Kind::Sparring(None) => match &self.entrants[..] {
                [only] if !only.disqualified => ([Some(only.athlete_id), None, None], true),
                _ => ([None; 3], false),
            },
        }
    }

    fn is_festival(&self) -> bool { matches!(self.kind, Kind::Festival) }
}

async fn tournament_with_results(db: &mut PgConnection, id: i32, now: NaiveDateTime) -> Result<Tournament, Fault> {
    let tournament = visible_tournament(db, id, now, false, "Torneo no encontrado").await?;
    if tournament.has_results() { Ok(tournament) } else { refuse(409, "Los resultados se conocen desde que empieza el torneo") }
}

async fn athletes(db: &mut PgConnection, ids: Vec<i32>) -> Result<HashMap<i32, PodiumAthleteRead>, Fault> {
    let rows = sqlx::query!("select a.id, a.name, a.club_id, k.name as club_name from athletes a join clubs k on k.id=a.club_id where a.id=any($1)", &ids).fetch_all(db).await?;
    Ok(rows.into_iter().map(|r| (r.id, PodiumAthleteRead { id: r.id, name: r.name, club_id: r.club_id, club_name: r.club_name })).collect())
}

pub async fn podiums(db: &mut PgConnection, tournament_id: i32, now: NaiveDateTime) -> Result<Vec<CategoryPodiumRead>, Fault> {
    let tournament = tournament_with_results(db, tournament_id, now).await?;
    let results: Vec<_> = categories_of(db, tournament.id).await?.into_iter().filter(|c| !c.is_festival()).map(|c| { let (medals, without_fight) = c.medals(); (c, medals, without_fight) }).collect();
    let people = athletes(db, results.iter().flat_map(|(_, medals, _)| medals.iter().copied().flatten()).collect()).await?;
    let person = |id: Option<i32>| id.and_then(|id| people.get(&id).cloned());
    Ok(results.into_iter().map(|(category, medals, without_fight)| CategoryPodiumRead {
        category_id: category.id, category_name: category.name, gold: person(medals[0]), silver: person(medals[1]), bronze: person(medals[2]), without_fight,
    }).collect())
}

pub async fn club_ranking(db: &mut PgConnection, tournament_id: i32, now: NaiveDateTime) -> Result<Vec<ClubRankingRead>, Fault> {
    const WITHOUT_FIGHT: usize = 3;
    const FESTIVAL: usize = 4;
    let tournament = tournament_with_results(db, tournament_id, now).await?;
    let mut won: Vec<(usize, i32)> = vec![];
    for category in categories_of(db, tournament.id).await? {
        if category.is_festival() { won.extend(category.entrants.iter().map(|e| (FESTIVAL, e.athlete_id))); continue; }
        let first = if matches!(category.kind, Kind::Sparring(None)) { WITHOUT_FIGHT } else { 0 };
        won.extend(category.medals().0.into_iter().zip([first, 1, 2]).filter_map(|(athlete, kind)| Some((kind, athlete?))));
    }
    let people = athletes(db, won.iter().map(|&(_, athlete)| athlete).collect()).await?;
    let mut clubs: BTreeMap<i32, ClubRankingRead> = BTreeMap::new();
    for (kind, athlete) in won {
        let person = &people[&athlete];
        let club = clubs.entry(person.club_id).or_insert_with(|| ClubRankingRead { club_id: person.club_id, club_name: person.club_name.clone(), points: 0, gold: 0, silver: 0, bronze: 0, without_fight: 0, festival: 0 });
        *[&mut club.gold, &mut club.silver, &mut club.bronze, &mut club.without_fight, &mut club.festival][kind] += 1;
        club.points += tournament.points[kind];
    }
    let mut ranking: Vec<_> = clubs.into_values().collect();
    ranking.sort_by(|a, b| (Reverse((a.points, a.gold, a.silver, a.bronze)), &a.club_name).cmp(&(Reverse((b.points, b.gold, b.silver, b.bronze)), &b.club_name)));
    Ok(ranking)
}
