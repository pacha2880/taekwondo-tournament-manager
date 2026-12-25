import json, os, re
from collections import Counter
import httpx, pytest
from fastapi.testclient import TestClient
from app import clock
OWNED = [(m, re.compile("^" + p + "$")) for m, p in (
    ("PUT", r"/api/v1/registrations/[^/]+/poomsae-score"), ("PUT", r"/api/v1/registrations/[^/]+/poomsae-absence"), ("DELETE", r"/api/v1/registrations/[^/]+/poomsae-absence"),
    ("POST", r"/api/v1/registrations/[^/]+/poomsae-score/corrections"), ("GET", r"/api/v1/registrations/[^/]+/poomsae-score/corrections"),
    ("GET", r"/api/v1/categories/[^/]+/poomsae-ranking"), ("GET", r"/api/v1/tournaments/[^/]+/podiums"), ("GET", r"/api/v1/tournaments/[^/]+/ranking"))]
count = Counter()
rust = httpx.Client(base_url=os.environ["RUST"], timeout=30)
original = TestClient.request
used = [False]
def request(self, method, url, **kw):
    path = str(url).split("?")[0]
    if not any(m == method.upper() and p.match(path) for m, p in OWNED): return original(self, method, url, **kw)
    count["a Rust"] += 1; used[0] = True
    headers = {**{k: v for k, v in self.headers.items() if k == "authorization"}, **(kw.get("headers") or {}), "x-ahora": clock.utc_now().strftime("%Y-%m-%dT%H:%M:%S.%f")}
    if any(v is None for v in headers.values()): headers = {k: v for k, v in headers.items() if v is not None}
    r = rust.request(method, str(url), headers=headers, params=kw.get("params"), json=kw.get("json"), content=kw.get("content"))
    return r
TestClient.request = request
touched = []
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    used[0] = False
    out = yield
    if used[0]: touched.append((item.nodeid, out.excinfo is None))
def pytest_terminal_summary(terminalreporter):
    ok = sum(o for _, o in touched)
    terminalreporter.write_line(f"RUST: {count['a Rust']} pedidos a Rust, {len(touched)} pruebas los usaron, {ok} pasan, {len(touched) - ok} fallan")
    for n, o in touched:
        if not o: terminalreporter.write_line("  falla " + n)
