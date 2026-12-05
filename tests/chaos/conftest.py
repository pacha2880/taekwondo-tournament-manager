import os

from hypothesis import HealthCheck, settings

_COMMON = dict(
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large, HealthCheck.filter_too_much],
)
# `humo`: para ver que el caos arranca. `corto`: el de siempre. `caos`: largo, para dejarlo corriendo.
settings.register_profile("humo", max_examples=5, stateful_step_count=40, **_COMMON)
settings.register_profile("corto", max_examples=30, stateful_step_count=40, **_COMMON)
settings.register_profile("caos", max_examples=1000, stateful_step_count=80, **_COMMON)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "corto"))
