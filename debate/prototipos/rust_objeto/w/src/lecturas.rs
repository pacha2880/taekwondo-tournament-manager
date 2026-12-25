pub const CATEGORIAS: &str = "select json_group_array(json(j)) as j from (select json_object('id', c.id, 'tournament_id', c.tournament_id, 'discipline', lower(c.discipline), 'gender', lower(c.gender),
 'age_label', c.age_label, 'min_age', c.min_age, 'max_age', c.max_age, 'weight_label', c.weight_label, 'min_weight', c.min_weight, 'max_weight', c.max_weight, 'rounds_to_win', c.rounds_to_win,
 'grade_group_id', c.grade_group_id, 'grade_group_name', g.name,
 'name', concat_ws(' · ', case when c.discipline='POOMSAE' then 'Poomsae' end, g.name, nullif(c.age_label,''), case when c.gender='MALE' then 'Masculino' else 'Femenino' end,
   case when c.discipline<>'POOMSAE' then nullif(c.weight_label,'') end),
 'has_bracket', json(iif(exists (select 1 from brackets b where b.category_id=c.id),'true','false')), 'is_festival', json(iif(d.position=0,'true','false')), 'area_id', c.area_id) j
 from categories c join age_divisions d on d.id=c.age_division_id left join grade_groups g on g.id=c.grade_group_id
 where c.tournament_id=?1 and (?2=0 or exists (select 1 from registrations r where r.category_id=c.id)) order by c.id)";

pub const LLAVE: &str = "select json_object('id', b.id, 'category_id', b.category_id, 'tournament_id', b.tournament_id, 'name', b.name, 'size', b.size, 'generated_at', substr(b.generated_at,1,26),
 'matches', (select json_group_array(json(j)) from (select json_object('id', m.id, 'round_number', m.round_number, 'slot', m.slot, 'athlete_red_id', m.athlete_red_id, 'athlete_blue_id', m.athlete_blue_id,
  'athlete_red_name', red.name, 'athlete_blue_name', blue.name,
  'athlete_red_disqualified', json(iif(exists (select 1 from registrations r where r.category_id=b.category_id and r.athlete_id=m.athlete_red_id and r.weigh_in_status in ('DISQUALIFIED','NO_SHOW')),'true','false')),
  'athlete_blue_disqualified', json(iif(exists (select 1 from registrations r where r.category_id=b.category_id and r.athlete_id=m.athlete_blue_id and r.weigh_in_status in ('DISQUALIFIED','NO_SHOW')),'true','false')),
  'winner_id', m.winner_id, 'winner_name', w.name, 'next_match_id', m.next_match_id, 'forfeited_athlete_id', m.forfeited_athlete_id, 'status', lower(m.status), 'area_id', m.area_id,
  'queue_position', m.queue_position, 'phase', case when m.status='PENDING' then lower(m.phase) end, 'red_inspected', json(iif(m.red_inspected,'true','false')), 'blue_inspected', json(iif(m.blue_inspected,'true','false')),
  'finished_at', m.finished_at, 'win_method', lower(m.win_method), 'in_combat', json(iif(m.status='PENDING' and exists (select 1 from round_scores s where s.match_id=m.id),'true','false')),
  'round_scores', (select json_group_array(json_object('id', s.id, 'match_id', s.match_id, 'round_number', s.round_number, 'red_points', s.red_points, 'blue_points', s.blue_points, 'round_winner_id', s.round_winner_id))
     from (select * from round_scores s where s.match_id=m.id order by s.id) s)) j
  from matches m left join athletes red on red.id=m.athlete_red_id left join athletes blue on blue.id=m.athlete_blue_id left join athletes w on w.id=m.winner_id where m.bracket_id=b.id order by m.id))) as j
 from brackets b join tournaments t on t.id=b.tournament_id where b.category_id=?1 and t.status<>'DRAFT'";

pub const INSCRIPCIONES: &str = "select json_group_array(json(j)) as j from (select json_object('id', r.id, 'athlete_id', r.athlete_id, 'category_id', r.category_id, 'weigh_in_status', lower(r.weigh_in_status),
 'poomsae_absence', lower(r.poomsae_absence), 'first_weight_kg', r.first_weight_kg, 'second_weight_kg', r.second_weight_kg, 'registered_by_account_id', r.registered_by_account_id,
 'athlete', json_object('id', a.id, 'name', a.name, 'ci', a.ci, 'birth_date', a.birth_date, 'gender', lower(a.gender), 'grade', lower(a.grade), 'weight_kg', a.weight_kg, 'height_cm', a.height_cm,
   'club_id', a.club_id, 'club', json_object('id', k.id, 'name', k.name), 'account_id', a.account_id),
 'category', json_object('id', c.id, 'tournament_id', c.tournament_id, 'discipline', lower(c.discipline), 'gender', lower(c.gender),
 'age_label', c.age_label, 'min_age', c.min_age, 'max_age', c.max_age, 'weight_label', c.weight_label, 'min_weight', c.min_weight, 'max_weight', c.max_weight, 'rounds_to_win', c.rounds_to_win,
 'grade_group_id', c.grade_group_id, 'grade_group_name', g.name,
 'name', concat_ws(' · ', case when c.discipline='POOMSAE' then 'Poomsae' end, g.name, nullif(c.age_label,''), case when c.gender='MALE' then 'Masculino' else 'Femenino' end,
   case when c.discipline<>'POOMSAE' then nullif(c.weight_label,'') end),
 'has_bracket', json(iif(exists (select 1 from brackets b where b.category_id=c.id),'true','false')), 'is_festival', json(iif(d.position=0,'true','false')), 'area_id', c.area_id)) j
 from registrations r join athletes a on a.id=r.athlete_id join clubs k on k.id=a.club_id join categories c on c.id=r.category_id join age_divisions d on d.id=c.age_division_id
 left join grade_groups g on g.id=c.grade_group_id where ?1=0 or c.tournament_id=?1 order by r.id)";

/// Informe que cruza torneos: por club, atletas, torneos y combates ganados en toda la historia.
pub const HISTORIA: &str = "select json_group_array(json_object('club', name, 'atletas', atletas, 'torneos', torneos, 'ganados', ganados)) as j from (
 select k.name, count(distinct a.id) atletas, count(distinct c.tournament_id) torneos,
  (select count(*) from matches m join athletes w on w.id=m.winner_id where w.club_id=k.id and m.status='FINISHED') ganados
 from clubs k join athletes a on a.club_id=k.id join registrations r on r.athlete_id=a.id join categories c on c.id=r.category_id group by k.id order by k.name)";
