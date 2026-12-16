import pytest

from app.config import check_production_settings

SAFE = {"SECRET_KEY": "clave-larga-aleatoria-de-32-bytes", "ADMIN_PASSWORD": "otra-clave"}
DEFAULTS = {"SECRET_KEY": "dev-secret-key", "ADMIN_PASSWORD": "admin"}


def test_defaults_and_short_keys_are_allowed_outside_deployed_environments_and_safe_values_everywhere():
    check_production_settings({})
    check_production_settings({"APP_ENV": "development"})
    check_production_settings({"SECRET_KEY": "corta"})
    check_production_settings({"APP_ENV": "development", "SECRET_KEY": "corta"})
    check_production_settings({"APP_ENV": "production", **SAFE})


@pytest.mark.parametrize("app_env", ["production", "staging"])
def test_deployed_environments_reject_missing_default_or_short_secrets(app_env):
    with pytest.raises(RuntimeError, match="SECRET_KEY, ADMIN_PASSWORD"):
        check_production_settings({"APP_ENV": app_env})
    with pytest.raises(RuntimeError, match="SECRET_KEY, ADMIN_PASSWORD"):
        check_production_settings({"APP_ENV": app_env, **DEFAULTS})
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD") as only_the_insecure_one:
        check_production_settings({"APP_ENV": app_env, **SAFE, "ADMIN_PASSWORD": "admin"})
    assert "SECRET_KEY" not in str(only_the_insecure_one.value)

    short_key = "clave-corta-de-20-bs"
    with pytest.raises(RuntimeError, match="SECRET_KEY de 32 bytes o más \\(tiene 20\\)") as short:
        check_production_settings({"APP_ENV": app_env, **SAFE, "SECRET_KEY": short_key})
    assert short_key not in str(short.value)
