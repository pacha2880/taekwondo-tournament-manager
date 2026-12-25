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
