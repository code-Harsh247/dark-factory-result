"""The service over HTTP as a separate process: health, concurrency, and a kill without
shutdown followed by a start on the same data folder.

Runs against $EXPOSURE_URL when it is set (for example a container started from the
Dockerfile); otherwise starts `python -m app.main` itself."""
from __future__ import annotations

import concurrent.futures
import os
import pathlib
import socket
import subprocess
import sys
import time

import httpx
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FLEET = {
    "teams": [{"team_id": "t1", "token": "tok-t1"}],
    "deployments": [{"deployment_id": f"d{i}", "team_id": "t1", "criticality": 1 + i % 5,
                     "windows": [0, 1, 2, 3, 4, 5, 6]} for i in range(60)],
    "feed_token": "feed", "scanner_token": "scanner", "ops_token": "ops",
}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_health(url: str, limit: float = 60) -> None:
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{url}/health", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise AssertionError("no /health")


class Proc:
    def __init__(self, folder: pathlib.Path):
        self.port, self.folder, self.proc = free_port(), folder, None
        self.url = f"http://127.0.0.1:{self.port}"

    def start(self):
        env = {**os.environ, "PORT": str(self.port), "DATA_DIR": str(self.folder)}
        self.proc = subprocess.Popen([sys.executable, "-m", "app.main"], cwd=ROOT, env=env)  # pylint: disable=consider-using-with
        wait_health(self.url)

    def kill(self):
        self.proc.kill()
        self.proc.wait()


@pytest.fixture
def server(tmp_path):
    if os.environ.get("EXPOSURE_URL"):
        yield None, os.environ["EXPOSURE_URL"].rstrip("/")
        return
    proc = Proc(tmp_path / "data")
    proc.start()
    yield proc, proc.url
    proc.kill()


def post(client, path, token, body, key):
    return client.post(path, json=body, headers={"Authorization": f"Bearer {token}",
                                                 "Idempotency-Key": key})


def test_concurrent_and_killed(server):
    proc, url = server
    with httpx.Client(base_url=url, timeout=10) as c:
        assert c.post("/_test/reset", json=FLEET).status_code == 204
        assert post(c, "/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0},
                    "r0").status_code == 201
        assert post(c, "/releases", "feed", {"package": "libz", "version": "2.0.0", "day": 0},
                    "r1").status_code == 201
        assert post(c, "/advisories", "feed", {
            "advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": None, "fixed": "2.0.0"}], "severity": 80,
            "likelihood": 10, "day": 0}, "a1").status_code == 201

    def scan(i):
        with httpx.Client(base_url=url, timeout=5) as one:
            started = time.monotonic()
            r = post(one, f"/deployments/d{i}/scans", "scanner",
                     {"day": 1, "packages": [{"package": "libz", "version": "1.0.0"}]}, f"s{i}")
            again = post(one, f"/deployments/d{i}/scans", "scanner",
                         {"day": 1, "packages": [{"package": "libz", "version": "1.0.0"}]},
                         f"s{i}")
            return r.status_code, again.status_code, r.json() == again.json(), \
                time.monotonic() - started

    with concurrent.futures.ThreadPoolExecutor(50) as pool:
        results = list(pool.map(scan, range(60)))
    assert all(r[:3] == (200, 200, True) for r in results)
    # Each pair is two requests: within the spec's 1 s each against a container; a service
    # started here shares the machine with the test and other work, so it gets more room.
    assert max(r[3] for r in results) < (2.0 if proc is None else 10.0)

    with httpx.Client(base_url=url, timeout=10) as c:
        plan = post(c, "/plans", "ops", {"day": 1, "slots": 10}, "p1")
        assert plan.status_code == 201 and len(plan.json()["plan"]["upgrades"]) == 10
        summary = c.get("/summary", headers={"Authorization": "Bearer ops"}).json()
        assert summary["open_exposures"] == 60
    if proc is None:
        return
    proc.kill()
    proc.start()
    with httpx.Client(base_url=url, timeout=10) as c:
        again = post(c, "/plans", "ops", {"day": 1, "slots": 10}, "p1")
        assert (again.status_code, again.json()) == (201, plan.json())
        assert c.get("/summary", headers={"Authorization": "Bearer ops"}).json() == summary
        stale = post(c, "/releases", "feed", {"package": "libz", "version": "3.0.0", "day": 0},
                     "late")
        assert (stale.status_code, stale.json()["error"]["code"]) == (409, "stale_time")


def test_dashboard_page_and_stage_2_state_survive_a_kill(server):
    proc, url = server
    with httpx.Client(base_url=url, timeout=10) as c:
        page = c.get("/dashboard")
        assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
        assert 'data-testid="dashboard-open"' in page.text
        assert c.post("/_test/reset", json=FLEET).status_code == 204
        for i, v in enumerate(("1.0", "1.1", "1.2")):
            assert post(c, "/releases", "feed", {"ecosystem": "heron", "package": "libz",
                                                 "version": v, "day": 0}, f"r{i}").status_code == 201
        assert post(c, "/advisories", "feed", {
            "advisory_id": "A1", "ecosystem": "heron", "package": "libz",
            "ranges": [{"introduced": None, "fixed": "1.1"}], "severity": 80,
            "likelihood": 10, "day": 0}, "a1").status_code == 201
        for i in range(3):
            assert post(c, f"/deployments/d{i}/scans", "scanner", {"day": 0, "packages": [
                {"ecosystem": "heron", "package": "libz", "version": "1.0.0"}]},
                f"s{i}").status_code == 200
        yank = post(c, "/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                          "version": "1.2.0", "day": 0}, "y1")
        assert yank.status_code == 200 and yank.json()["yank"]["version"] == "1.2"
        freeze = post(c, "/freezes", "ops", {"deployment_id": "d1", "from": 0, "until": 2,
                                             "day": 0}, "f1")
        assert freeze.status_code == 201
    if proc is not None:
        proc.kill()
        proc.start()
    with httpx.Client(base_url=url, timeout=10) as c:
        assert post(c, "/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                          "version": "1.2.0", "day": 0}, "y1").json() == yank.json()
        plan = post(c, "/plans", "ops", {"day": 0, "slots": 1}, "p0").json()["plan"]
        moved = sorted((u["deployment_id"], u["version"]) for u in plan["upgrades"])
        assert moved == [("d0", "1.1"), ("d2", "1.1")]      # d1 is frozen; 1.2 is yanked


def test_requirements_and_the_past_survive_a_kill(server):
    proc, url = server
    wren = {"ecosystem": "wren"}
    with httpx.Client(base_url=url, timeout=10) as c:
        assert c.post("/_test/reset", json=FLEET).status_code == 204
        for i, (package, version, requires) in enumerate((
                ("libz", "1.0.0", []), ("libz", "1.1.0", []),
                ("api", "1.0.0", [{"package": "libz", "range": {"introduced": None,
                                                                "fixed": "1.1.0"}}]),
                ("api", "2.0.0", [{"package": "libz", "range": {"introduced": "1.1.0",
                                                                "fixed": None}}]))):
            answer = post(c, "/releases", "feed", {**wren, "package": package,
                                                   "version": version, "day": 0,
                                                   "requires": requires}, f"r{i}")
            assert answer.status_code == 201 and answer.json()["release"]["requires"] == requires
        assert post(c, "/deployments/d0/scans", "scanner", {"day": 1, "packages": [
            {**wren, "package": "api", "version": "1.0.0"},
            {**wren, "package": "libz", "version": "1.0.0"}]}, "s1").status_code == 200
        assert post(c, "/advisories", "feed", {
            **wren, "advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": None, "fixed": "1.1.0"}], "severity": 80,
            "likelihood": 10, "day": 2}, "a1").status_code == 201
        assert post(c, "/deployments/d0/changes", "ops", {"day": 3, "criticality": 1},
                    "c1").status_code == 200
        ops = {"Authorization": "Bearer ops"}
        before = [c.get(f"{path}?as_of={day}", headers=ops).json()
                  for day in range(4) for path in ("/exposures", "/summary", "/deployments/d0")]
        assert before[3]["exposures"] == [] and before[6]["exposures"][0]["via"] == ["api"]
    if proc is not None:
        proc.kill()
        proc.start()
    with httpx.Client(base_url=url, timeout=10) as c:
        after = [c.get(f"{path}?as_of={day}", headers=ops).json()
                 for day in range(4) for path in ("/exposures", "/summary", "/deployments/d0")]
        assert after == before
        plan = post(c, "/plans", "ops", {"day": 7, "slots": 2}, "p7").json()["plan"]
        assert sorted((u["package"], u["version"]) for u in plan["upgrades"]) == [
            ("api", "2.0.0"), ("libz", "1.1.0")]
