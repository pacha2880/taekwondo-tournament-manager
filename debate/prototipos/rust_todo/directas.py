import sys, json, pytest
from collections import defaultdict
APP = "/home/claude/taekwondo-tournament-manager/app/"; TESTS = "/home/claude/taekwondo-tournament-manager/tests/"
HARMLESS = ("app/models.py", "app/clock.py", "app/auth.py", "app/database.py", "app/__init__.py", "app/main.py")
rows = {}; state = {"calls": set(), "patches": set()}
def prof(frame, event, arg):
    if event != "call": return
    f = frame.f_code.co_filename
    if f.startswith(APP) and frame.f_back and frame.f_back.f_code.co_filename.startswith(TESTS):
        short = "app/" + f[len(APP):]
        if short not in HARMLESS and frame.f_code.co_name != "<module>": state["calls"].add(short + ":" + frame.f_code.co_name)
real = pytest.MonkeyPatch.setattr
def setattr_(self, target, name=None, *a, **k):
    mod = getattr(target, "__name__", str(target)) if not isinstance(target, str) else target
    caller = sys._getframe(1).f_code.co_name
    if "app." in str(mod) and caller not in ("clock", "_cheap_password_hashing"): state["patches"].add(f"{mod}.{name}")
    if "app." not in str(mod) and getattr(target, "__module__", "") and str(getattr(target, "__module__", "")).startswith("app.") : state["patches"].add(f"{target}.{name}")
    return real(self, target, name, *a, **k)
pytest.MonkeyPatch.setattr = setattr_
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item):
    state["calls"], state["patches"] = set(), set(); sys.setprofile(prof)
    yield
    sys.setprofile(None); rows[item.nodeid] = (sorted(state["calls"]), sorted(state["patches"]))
def pytest_sessionfinish():
    json.dump(rows, open("/tmp/b-3/directas.json", "w"), indent=1)
