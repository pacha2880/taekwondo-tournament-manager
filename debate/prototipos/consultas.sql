-- categorias
select c.id, c.tournament_id, lower(c.discipline::text) as discipline, lower(c.gender::text) as gender, c.age_label, c.min_age, c.max_age,
       c.weight_label, c.min_weight, c.max_weight, c.rounds_to_win, c.grade_group_id, g.name as grade_group_name,
       concat_ws(' · ',
           case when c.discipline = 'POOMSAE' then 'Poomsae' end, g.name, nullif(c.age_label, ''),
           case when c.gender = 'MALE' then 'Masculino' else 'Femenino' end,
           case when c.discipline <> 'POOMSAE' then nullif(c.weight_label, '') end) as name,
       exists (select 1 from brackets b where b.category_id = c.id) as has_bracket, d.position = 0 as is_festival, c.area_id
from categories c
join age_divisions d on d.id = c.age_division_id
left join grade_groups g on g.id = c.grade_group_id
where c.tournament_id = $1 and ($2 is false or exists (select 1 from registrations r where r.category_id = c.id))
order by c.id
-- llave
select b.id, b.category_id, b.tournament_id, b.name, b.size, b.generated_at
from brackets b join tournaments t on t.id = b.tournament_id
where b.category_id = $1 and t.status <> 'DRAFT'
-- combates
select m.id, m.round_number, m.slot, m.athlete_red_id, m.athlete_blue_id, red.name as athlete_red_name, blue.name as athlete_blue_name,
       exists (select 1 from registrations r where r.category_id = $2 and r.athlete_id = m.athlete_red_id and r.weigh_in_status in ('DISQUALIFIED', 'NO_SHOW')) as athlete_red_disqualified,
       exists (select 1 from registrations r where r.category_id = $2 and r.athlete_id = m.athlete_blue_id and r.weigh_in_status in ('DISQUALIFIED', 'NO_SHOW')) as athlete_blue_disqualified,
       m.winner_id, winner.name as winner_name, m.next_match_id, m.forfeited_athlete_id, lower(m.status::text) as status, m.area_id, m.queue_position,
       case when m.status = 'PENDING' then lower(m.phase::text) end as phase, m.red_inspected, m.blue_inspected, m.finished_at, lower(m.win_method::text) as win_method
from matches m
left join athletes red on red.id = m.athlete_red_id
left join athletes blue on blue.id = m.athlete_blue_id
left join athletes winner on winner.id = m.winner_id
where m.bracket_id = $1
order by m.id
-- rounds
select s.match_id, s.id, s.round_number, s.red_points, s.blue_points, s.round_winner_id
from round_scores s join matches m on m.id = s.match_id
where m.bracket_id = $1
order by s.id
-- inscripciones
select r.id, r.athlete_id, r.category_id, lower(r.weigh_in_status::text) as weigh_in_status, lower(r.poomsae_absence) as poomsae_absence, r.first_weight_kg,
       r.second_weight_kg, r.registered_by_account_id, a.name as athlete_name, a.ci, a.birth_date, lower(a.gender::text) as gender,
       lower(a.grade::text) as grade, a.weight_kg, a.height_cm, a.club_id, k.name as club_name, a.account_id
from registrations r
join athletes a on a.id = r.athlete_id
join clubs k on k.id = a.club_id
join categories c on c.id = r.category_id
where c.tournament_id = $1
order by r.id
-- resumen
select b.category_id, count(m.id) filter (where m.status = 'PENDING') as pending, count(m.id) filter (where m.status in ('FINISHED', 'WALKOVER')) as played,
       count(m.id) as matches
from brackets b join matches m on m.bracket_id = b.id
where b.tournament_id = $1
group by b.category_id
order by b.category_id
