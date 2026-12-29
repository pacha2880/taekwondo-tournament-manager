CONTROL_TABLE, INSPECTOR, WEIGH_IN, AWARDS, ADMIN = "control_table", "inspector", "weigh_in", "awards", "admin"
TEAM_ROLES = (CONTROL_TABLE, INSPECTOR, WEIGH_IN, AWARDS)
ANYONE = "anyone"
ANY_TOKEN = "any_token"
ADMIN_ONLY = frozenset()
ACCOUNT_ONLY = "account"

_AUTH_AND_HEALTH = {
    ("POST", "/api/v1/auth/login"): ANYONE,
    ("GET", "/health"): ANYONE,
    ("GET", "/api/v1/auth/me"): ANY_TOKEN,
}
_PUBLIC_READS_SOME_RICHER_WITH_ADMIN_TOKEN = {
    ("GET", path): ANYONE
    for path in [
        "/api/v1/areas/{area_id}/queue",
        "/api/v1/categories",
        "/api/v1/categories/{category_id}",
        "/api/v1/categories/{category_id}/bracket",
        "/api/v1/categories/{category_id}/registrants",
        "/api/v1/categories/{category_id}/poomsae-ranking",
        "/api/v1/clubs",
        "/api/v1/clubs/{club_id}",
        "/api/v1/exhibition-brackets/{bracket_id}",
        "/api/v1/matches/{match_id}",
        "/api/v1/tournaments",
        "/api/v1/tournaments/{tournament_id}",
        "/api/v1/tournaments/{tournament_id}/areas",
        "/api/v1/tournaments/{tournament_id}/athletes/{athlete_id}/matches",
        "/api/v1/tournaments/{tournament_id}/category-structure",
        "/api/v1/tournaments/{tournament_id}/clubs/{club_id}/matches",
        "/api/v1/tournaments/{tournament_id}/exhibition-brackets",
        "/api/v1/tournaments/{tournament_id}/live",
        "/api/v1/tournaments/{tournament_id}/live/stream",
        "/api/v1/tournaments/{tournament_id}/podiums",
        "/api/v1/tournaments/{tournament_id}/ranking",
    ]
}
_CONTROL_TABLE_ROLE = {
    ("POST", "/api/v1/matches/{match_id}/call"): {CONTROL_TABLE},
    ("DELETE", "/api/v1/matches/{match_id}/call"): {CONTROL_TABLE},
    ("POST", "/api/v1/matches/{match_id}/rounds"): {CONTROL_TABLE},
    ("POST", "/api/v1/matches/{match_id}/forfeit"): {CONTROL_TABLE},
    ("PUT", "/api/v1/registrations/{registration_id}/poomsae-score"): {CONTROL_TABLE},
    ("PUT", "/api/v1/registrations/{registration_id}/poomsae-absence"): {CONTROL_TABLE},
    ("DELETE", "/api/v1/registrations/{registration_id}/poomsae-absence"): {CONTROL_TABLE},
    ("DELETE", "/api/v1/matches/{match_id}/forfeit"): {CONTROL_TABLE},
}
_INSPECTOR_ROLE = {
    ("PUT", "/api/v1/matches/{match_id}/inspection"): {INSPECTOR},
}
_WEIGH_IN_ROLE = {
    ("GET", "/api/v1/registrations"): {WEIGH_IN},
    ("POST", "/api/v1/registrations/{registration_id}/weigh-in"): {WEIGH_IN},
    ("DELETE", "/api/v1/registrations/{registration_id}/weigh-in"): {WEIGH_IN},
    ("POST", "/api/v1/registrations/{registration_id}/second-weigh-in"): {WEIGH_IN},
    ("POST", "/api/v1/registrations/{registration_id}/disqualify"): {WEIGH_IN},
}
_AWARDS_ROLE = {
    ("GET", "/api/v1/tournaments/{tournament_id}/awards"): {AWARDS},
    ("PUT", "/api/v1/registrations/{registration_id}/award"): {AWARDS},
    ("DELETE", "/api/v1/registrations/{registration_id}/award"): {AWARDS},
    ("GET", "/api/v1/categories/{category_id}/scoresheet"): {CONTROL_TABLE, AWARDS},
}
_FIREBASE_ACCOUNTS_ONLY_LOGIN_TOKEN_GETS_403 = {
    (method, f"/api/v1/account{path}"): ACCOUNT_ONLY
    for method, path in [
        ("GET", ""),
        ("GET", "/athletes"),
        ("POST", "/athletes"),
        ("GET", "/athletes/{athlete_id}"),
        ("PATCH", "/athletes/{athlete_id}"),
        ("GET", "/athletes/{athlete_id}/eligible-categories"),
        ("GET", "/registrations"),
        ("POST", "/registrations"),
        ("DELETE", "/registrations/{registration_id}"),
    ]
}
_ADMIN_ONLY_ENDPOINTS = {
    (method, path): ADMIN_ONLY
    for method, path in [
        ("POST", "/api/v1/alerts/test"),
        ("PATCH", "/api/v1/areas/{area_id}"),
        ("DELETE", "/api/v1/areas/{area_id}"),
        ("PUT", "/api/v1/areas/{area_id}/queue"),
        ("POST", "/api/v1/athletes"),
        ("GET", "/api/v1/accounts"),
        ("PATCH", "/api/v1/accounts/{account_id}"),
        ("PUT", "/api/v1/athletes/{athlete_id}/account"),
        ("DELETE", "/api/v1/athletes/{athlete_id}/account"),
        ("GET", "/api/v1/athletes"),
        ("GET", "/api/v1/athletes/{athlete_id}"),
        ("PATCH", "/api/v1/athletes/{athlete_id}"),
        ("GET", "/api/v1/athletes/{athlete_id}/eligible-categories"),
        ("GET", "/api/v1/categories/{category_id}/eligible-athletes"),
        ("POST", "/api/v1/clubs"),
        ("PATCH", "/api/v1/clubs/{club_id}"),
        ("DELETE", "/api/v1/exhibition-brackets/{bracket_id}"),
        ("POST", "/api/v1/matches/{match_id}/corrections"),
        ("POST", "/api/v1/registrations/{registration_id}/poomsae-score/corrections"),
        ("GET", "/api/v1/registrations/{registration_id}/poomsae-score/corrections"),
        ("GET", "/api/v1/matches/{match_id}/corrections"),
        ("POST", "/api/v1/matches/{match_id}/move"),
        ("POST", "/api/v1/registrations"),
        ("PATCH", "/api/v1/registrations/{registration_id}"),
        ("DELETE", "/api/v1/registrations/{registration_id}"),
        ("GET", "/api/v1/team-users"),
        ("POST", "/api/v1/team-users"),
        ("PATCH", "/api/v1/team-users/{user_id}"),
        ("POST", "/api/v1/tournaments"),
        ("PATCH", "/api/v1/tournaments/{tournament_id}"),
        ("POST", "/api/v1/tournaments/{tournament_id}/areas"),
        ("PUT", "/api/v1/tournaments/{tournament_id}/category-areas"),
        ("PUT", "/api/v1/tournaments/{tournament_id}/category-structure"),
        ("POST", "/api/v1/tournaments/{tournament_id}/close-registration"),
        ("POST", "/api/v1/tournaments/{tournament_id}/exhibition-brackets"),
        ("GET", "/api/v1/tournaments/{tournament_id}/exhibition-candidates"),
        ("GET", "/api/v1/tournaments/{tournament_id}/outbox"),
        ("POST", "/api/v1/tournaments/{tournament_id}/outbox/retry"),
        ("POST", "/api/v1/tournaments/{tournament_id}/finish"),
        ("POST", "/api/v1/tournaments/{tournament_id}/open-registration"),
        ("POST", "/api/v1/tournaments/{tournament_id}/start"),
    ]
}
PERMISSIONS = {
    **_AUTH_AND_HEALTH,
    **_PUBLIC_READS_SOME_RICHER_WITH_ADMIN_TOKEN,
    **_CONTROL_TABLE_ROLE,
    **_INSPECTOR_ROLE,
    **_WEIGH_IN_ROLE,
    **_AWARDS_ROLE,
    **_FIREBASE_ACCOUNTS_ONLY_LOGIN_TOKEN_GETS_403,
    **_ADMIN_ONLY_ENDPOINTS,
}


def can(roles: frozenset[str] | None, permission) -> bool:
    login_token_is_not_a_firebase_id_token = permission == ACCOUNT_ONLY
    if login_token_is_not_a_firebase_id_token:
        return False
    if permission == ANYONE:
        return True
    without_token = roles is None
    if without_token:
        return False
    return permission == ANY_TOKEN or ADMIN in roles or bool(roles & permission)
