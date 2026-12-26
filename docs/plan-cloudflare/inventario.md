# Inventario

Sacado de `app.openapi()` de `dev` en `62e3bbe`: **91 operaciones en 65 rutas, 86 esquemas y 19 tablas**. La web de Kike usa **40**
(`develop` en `1b345d9`, del 2 de diciembre).

- **Grupo:** la tarea de [`piezas.md`](piezas.md) que la porta.
- **Token:** «opcional» es que sin token se ve menos, nunca otra forma.
- **Juez:** cuántas pruebas de API la llaman por HTTP y los dos archivos que más lo hacen (`api_areas` es `tests/test_api_areas.py`). No
  cuenta el simulador ni el caos. Ninguna operación queda sin juez.

| Grupo | Operación | Ruta | Token | Kike | Juez | Dónde |
|---|---|---|---|---|---|---|
| P1 | `list_categories` | GET `/categories` | opcional | sí | 52 | `api_poomsae_categories`, `api_areas` |
| P1 | `create_round_score` | POST `/matches/{match_id}/rounds` | token | sí | 50 | `api_corrections`, `api_awards` |
| L1 | `list_clubs` | GET `/clubs` | — | sí | 24 | `api_queue`, `api_areas` |
| L1 | `get_club` | GET `/clubs/{club_id}` | — |  | 8 | `api_clubs`, `input_limits` |
| L1 | `list_tournaments` | GET `/tournaments` | opcional | sí | 7 | `api_accounts`, `api_permissions` |
| L1 | `get_tournament` | GET `/tournaments/{tournament_id}` | opcional | sí | 283 | `api_poomsae_scores`, `api_poomsae_medals` |
| L1 | `get_category` | GET `/categories/{category_id}` | opcional | sí | 239 | `api_poomsae_scores`, `api_poomsae_medals` |
| L1 | `list_category_registrants` | GET `/categories/{category_id}/registrants` | opcional | sí | 8 | `api_permissions`, `api_visibility` |
| L1 | `get_category_structure` | GET `/tournaments/{tournament_id}/category-structure` | opcional | sí | 18 | `api_category_structure`, `api_poomsae_categories` |
| L1 | `list_areas` | GET `/tournaments/{tournament_id}/areas` | opcional |  | 30 | `api_queue`, `api_areas` |
| L1 | `health_check` | GET `/health` | — | sí | 2 | `api_permissions`, `version` |
| L2 | `get_bracket` | GET `/categories/{category_id}/bracket` | opcional | sí | 74 | `api_podiums`, `api_corrections` |
| L2 | `list_exhibition_brackets` | GET `/tournaments/{tournament_id}/exhibition-brackets` | opcional | sí | 6 | `api_permissions`, `api_auth` |
| L2 | `get_exhibition_bracket` | GET `/exhibition-brackets/{bracket_id}` | opcional | sí | 7 | `api_exhibition`, `api_permissions` |
| L2 | `get_match` | GET `/matches/{match_id}` | — |  | 26 | `api_match_phases`, `api_corrections` |
| L3 | `list_tournament_podiums` | GET `/tournaments/{tournament_id}/podiums` | — | sí | 42 | `api_poomsae_medals`, `api_podiums` |
| L3 | `get_tournament_ranking` | GET `/tournaments/{tournament_id}/ranking` | — | sí | 25 | `api_podiums`, `api_poomsae_medals` |
| L3 | `get_poomsae_ranking` | GET `/categories/{category_id}/poomsae-ranking` | opcional |  | 16 | `api_poomsae_scores`, `api_poomsae_absence` |
| L4 | `get_area_queue` | GET `/areas/{area_id}/queue` | opcional |  | 25 | `api_queue`, `api_areas` |
| L5 | `get_live_board` | GET `/tournaments/{tournament_id}/live` | opcional |  | 8 | `api_live`, `api_permissions` |
| L5 | `stream_live_board` | GET `/tournaments/{tournament_id}/live/stream` | opcional |  | 4 | `api_auth`, `api_live` |
| L4 | `list_athlete_matches` | GET `/tournaments/{tournament_id}/athletes/{athlete_id}/matches` | opcional |  | 9 | `api_permissions`, `api_my_matches` |
| L4 | `list_club_matches` | GET `/tournaments/{tournament_id}/clubs/{club_id}/matches` | opcional |  | 8 | `api_my_matches`, `api_permissions` |
| M1 | `forfeit_match` | POST `/matches/{match_id}/forfeit` | token | sí | 17 | `api_forfeit`, `api_abandonment` |
| M1 | `undo_forfeit` | DELETE `/matches/{match_id}/forfeit` | token | sí | 9 | `api_forfeit`, `api_abandonment` |
| M1 | `create_match_correction` | POST `/matches/{match_id}/corrections` | token |  | 10 | `api_corrections`, `api_permissions` |
| M1 | `list_match_corrections` | GET `/matches/{match_id}/corrections` | token |  | 4 | `api_corrections`, `api_permissions` |
| M2 | `call_match_to_inspection` | POST `/matches/{match_id}/call` | token |  | 9 | `api_match_phases`, `api_permissions` |
| M2 | `undo_match_call` | DELETE `/matches/{match_id}/call` | token |  | 5 | `api_match_phases`, `api_permissions` |
| M2 | `set_match_inspection` | PUT `/matches/{match_id}/inspection` | token |  | 10 | `api_match_phases`, `api_accounts` |
| M2 | `reorder_area_queue` | PUT `/areas/{area_id}/queue` | token |  | 6 | `api_queue`, `api_permissions` |
| M2 | `move_match_to_area` | POST `/matches/{match_id}/move` | token |  | 7 | `api_queue`, `api_permissions` |
| M3 | `record_score` | PUT `/registrations/{registration_id}/poomsae-score` | token |  | 74 | `api_poomsae_scores`, `api_poomsae_medals` |
| M3 | `mark_absence` | PUT `/registrations/{registration_id}/poomsae-absence` | token |  | 15 | `api_poomsae_absence`, `api_permissions` |
| M3 | `clear_absence` | DELETE `/registrations/{registration_id}/poomsae-absence` | token |  | 9 | `api_poomsae_absence`, `api_permissions` |
| M3 | `create_poomsae_score_correction` | POST `/registrations/{registration_id}/poomsae-score/corrections` | token |  | 17 | `api_poomsae_scores`, `api_permissions` |
| M3 | `list_poomsae_score_corrections` | GET `/registrations/{registration_id}/poomsae-score/corrections` | token |  | 9 | `api_poomsae_scores`, `api_permissions` |
| M4 | `list_awards` | GET `/tournaments/{tournament_id}/awards` | token |  | 20 | `api_awards`, `api_poomsae_medals` |
| M4 | `mark_award_delivered` | PUT `/registrations/{registration_id}/award` | token |  | 12 | `api_awards`, `api_poomsae_medals` |
| M4 | `unmark_award_delivered` | DELETE `/registrations/{registration_id}/award` | token |  | 6 | `api_awards`, `api_permissions` |
| M4 | `get_scoresheet` | GET `/categories/{category_id}/scoresheet` | token |  | 7 | `api_awards`, `api_permissions` |
| M5 | `record_weigh_in` | POST `/registrations/{registration_id}/weigh-in` | token | sí | 106 | `api_queue`, `api_podiums` |
| M5 | `clear_weigh_in` | DELETE `/registrations/{registration_id}/weigh-in` | token | sí | 7 | `api_weigh_in`, `api_auth` |
| M5 | `allow_second_weigh_in` | POST `/registrations/{registration_id}/second-weigh-in` | token | sí | 8 | `api_weigh_in`, `api_auth` |
| M5 | `disqualify_for_weight` | POST `/registrations/{registration_id}/disqualify` | token | sí | 7 | `api_weigh_in`, `api_auth` |
| M6 | `list_exhibition_candidates` | GET `/tournaments/{tournament_id}/exhibition-candidates` | token | sí | 22 | `api_podiums`, `api_queue` |
| M6 | `create_exhibition_bracket` | POST `/tournaments/{tournament_id}/exhibition-brackets` | token | sí | 11 | `api_exhibition`, `api_queue` |
| M6 | `delete_exhibition_bracket` | DELETE `/exhibition-brackets/{bracket_id}` | token | sí | 5 | `api_exhibition`, `api_permissions` |
| A1 | `create_club` | POST `/clubs` | token | sí | 283 | `api_poomsae_scores`, `api_poomsae_medals` |
| A1 | `update_club` | PATCH `/clubs/{club_id}` | token | sí | 9 | `input_limits`, `api_clubs` |
| A1 | `create_area` | POST `/tournaments/{tournament_id}/areas` | token |  | 8 | `api_areas`, `input_limits` |
| A1 | `update_area` | PATCH `/areas/{area_id}` | token |  | 3 | `api_areas`, `api_permissions` |
| A1 | `delete_area` | DELETE `/areas/{area_id}` | token |  | 9 | `api_areas`, `api_poomsae_categories` |
| A1 | `assign_areas_to_categories` | PUT `/tournaments/{tournament_id}/category-areas` | token |  | 24 | `api_areas`, `api_queue` |
| A2 | `create_athlete` | POST `/athletes` | token | sí | 178 | `api_athletes`, `api_poomsae_categories` |
| A2 | `list_athletes` | GET `/athletes` | token | sí | 8 | `api_account_athletes`, `api_auth` |
| A2 | `get_athlete` | GET `/athletes/{athlete_id}` | token |  | 12 | `api_athletes`, `api_account_athletes` |
| A2 | `update_athlete` | PATCH `/athletes/{athlete_id}` | token | sí | 32 | `api_athletes`, `input_limits` |
| A2 | `list_eligible_categories` | GET `/athletes/{athlete_id}/eligible-categories` | token |  | 5 | `api_athletes`, `input_limits` |
| A2 | `list_eligible_athletes` | GET `/categories/{category_id}/eligible-athletes` | token | sí | 3 | `api_categories`, `api_permissions` |
| A3 | `create_registration` | POST `/registrations` | token | sí | 150 | `api_poomsae_categories`, `api_podiums` |
| A3 | `list_registrations` | GET `/registrations` | token | sí | 211 | `api_poomsae_scores`, `api_poomsae_medals` |
| A3 | `update_registration_category` | PATCH `/registrations/{registration_id}` | token |  | 8 | `api_admin_corrects`, `api_permissions` |
| A3 | `delete_registration` | DELETE `/registrations/{registration_id}` | token | sí | 8 | `api_admin_corrects`, `api_registrations` |
| A4 | `create_tournament` | POST `/tournaments` | token | sí | 300 | `api_poomsae_scores`, `api_poomsae_medals` |
| A4 | `update_tournament` | PATCH `/tournaments/{tournament_id}` | token | sí | 283 | `api_poomsae_scores`, `api_poomsae_medals` |
| A4 | `open_registration` | POST `/tournaments/{tournament_id}/open-registration` | token | sí | 279 | `api_poomsae_scores`, `api_poomsae_medals` |
| A4 | `close_registration` | POST `/tournaments/{tournament_id}/close-registration` | token | sí | 212 | `api_poomsae_scores`, `api_poomsae_medals` |
| A4 | `update_category_structure` | PUT `/tournaments/{tournament_id}/category-structure` | token | sí | 11 | `api_category_structure`, `api_poomsae_categories` |
| A5 | `start_tournament` | POST `/tournaments/{tournament_id}/start` | token | sí | 197 | `api_poomsae_scores`, `api_poomsae_medals` |
| A5 | `finish_tournament` | POST `/tournaments/{tournament_id}/finish` | token | sí | 24 | `api_tournaments`, `api_poomsae_absence` |
| I1 | `login` | POST `/auth/login` | — | sí | 8 | `api_team_users`, `api_auth` |
| I1 | `read_current_user` | GET `/auth/me` | token |  | 5 | `api_team_users`, `api_accounts` |
| I1 | `list_team_users` | GET `/team-users` | token |  | 4 | `api_team_users`, `api_permissions` |
| I1 | `create_team_user` | POST `/team-users` | token |  | 13 | `api_team_users`, `api_poomsae_scores` |
| I1 | `update_team_user` | PATCH `/team-users/{user_id}` | token |  | 3 | `api_permissions`, `input_limits` |
| I2 | `read_my_account` | GET `/account` | token |  | 10 | `api_accounts`, `api_account_athletes` |
| I2 | `list_my_athletes` | GET `/account/athletes` | token |  | 7 | `api_account_athletes`, `api_accounts` |
| I2 | `create_my_athlete` | POST `/account/athletes` | token |  | 22 | `api_account_athletes`, `api_account_registrations` |
| I2 | `read_my_athlete` | GET `/account/athletes/{athlete_id}` | token |  | 6 | `api_account_athletes`, `api_athlete_duplicates` |
| I2 | `update_my_athlete` | PATCH `/account/athletes/{athlete_id}` | token |  | 7 | `api_account_athletes`, `api_athlete_duplicates` |
| I2 | `list_my_athlete_eligible_categories` | GET `/account/athletes/{athlete_id}/eligible-categories` | token |  | 5 | `api_account_athletes`, `api_permissions` |
| I2 | `list_my_registrations` | GET `/account/registrations` | token |  | 6 | `api_account_athletes`, `api_account_registrations` |
| I2 | `create_my_registration` | POST `/account/registrations` | token |  | 12 | `api_account_registrations`, `api_account_athletes` |
| I2 | `delete_my_registration` | DELETE `/account/registrations/{registration_id}` | token |  | 5 | `api_account_registrations`, `api_admin_corrects` |
| I2 | `list_accounts` | GET `/accounts` | token |  | 4 | `api_accounts`, `api_permissions` |
| I2 | `update_account` | PATCH `/accounts/{account_id}` | token |  | 3 | `api_accounts`, `api_permissions` |
| I2 | `link_athlete_to_account` | PUT `/athletes/{athlete_id}/account` | token |  | 3 | `api_account_athletes`, `api_permissions` |
| I2 | `unlink_athlete_from_account` | DELETE `/athletes/{athlete_id}/account` | token |  | 3 | `api_account_athletes`, `api_permissions` |
| I3 | `list_outbox` | GET `/tournaments/{tournament_id}/outbox` | token |  | 3 | `api_permissions`, `closing_emails` |
| I3 | `retry_outbox` | POST `/tournaments/{tournament_id}/outbox/retry` | token |  | 3 | `api_permissions`, `closing_emails` |

**Ruta nueva**, en Python en `Z8` y portada en `P2`: `GET /tournaments/{tournament_id}/progress` (`get_tournament_progress`), token opcional. Por categoría con
inscritos: `category_id`, `registrants`, `matches`, `pending_matches` y `athletes`. El nombre y los campos son una propuesta para acordar con
Kike. Sin token, antes del Pesaje responde 403 como la lista de inscritos.

**Fuera del contrato pero en uso:** `/`, `/docs`, `/redoc` y `/openapi.json`. De este último genera Kike sus tipos (`npm run api:types`).

Lo que no es una ruta (sorteo, vigilante, contraseñas, migraciones…) está en [`diseno.md`](diseno.md), «Las piezas que no son rutas».
