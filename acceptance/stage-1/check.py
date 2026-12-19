"""Run against a disposable Stage 1 service: python check.py URL RESTART_COMMAND."""
import copy
import itertools
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen


URL, RESTART = sys.argv[1:]
keys = itertools.count()
AUTO = object()
ROOT = "/deployments/"
RESET = {
    "teams": [{"team_id": "T", "token": "team"}, {"team_id": "U", "token": "other"}],
    "deployments": [
        {"deployment_id": "Z", "team_id": "T", "criticality": 3, "windows": [0]},
        {"deployment_id": "a", "team_id": "U", "criticality": 4, "windows": [1]},
    ],
    "feed_token": "feed", "scanner_token": "scan", "ops_token": "ops",
}


def call(path, status=200, token="ops", body=None, key=AUTO, error=None):
    headers = {}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    timeout = 10 if path in ("/_test/reset", "/_test/import") else 1
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        if key is not None:
            headers["Idempotency-Key"] = str(next(keys)) if key is AUTO else key
    start = time.monotonic()
    try:
        response = urlopen(Request(URL + path, data, headers), timeout=timeout)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        assert time.monotonic() - start <= timeout, path
        assert response.code == status, (path, status, response.code, raw[:500])
    if not raw or path == "/health":
        return None
    result = json.loads(raw)
    if error:
        assert set(result) == {"error"} and set(result["error"]) == {"code", "message"}, result
        assert result["error"]["code"] == error and isinstance(result["error"]["message"], str), result
    return result


def release(version, day=0, package="lib", **kw):
    return call("/releases", token=kw.pop("token", "feed"),
                status=kw.pop("status", 201),
                body=dict(package=package, version=version, day=day), **kw)


def scan(deployment, day, packages, **kw):
    return call(ROOT + deployment + "/scans", token="scan",
                status=kw.pop("status", 200),
                body=dict(day=day, packages=packages), **kw)


def ready():
    deadline = time.monotonic() + 60
    while True:
        try:
            call("/health", token=None)
            return
        except (OSError, AssertionError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(.25)


def contract():
    ready()
    call("/_test/reset", 204, None, RESET)
    for field, value in [("criticality", True), ("windows", [0, 0]),
                         ("team_id", "absent"), ("deployment_id", "bad/id")]:
        invalid = copy.deepcopy(RESET)
        invalid["deployments"][0][field] = value
        call("/_test/reset", 422, None, invalid, error="validation_failed")
    for token, status, error in [(None, 401, "unauthenticated"),
                                 ("bogus", 401, "unauthenticated"),
                                 ("feed", 403, "forbidden"),
                                 ("scan", 404, "not_found")]:
        call(ROOT + "absent/scans", status, token, b"{", error=error)
    call(ROOT + "Z/scans", 422, "scan", b"{", error="validation_failed")
    call(ROOT + "a", 404, "team", error="not_found")
    initial = dict(RESET["deployments"][0], packages=[], last_scan_day=None)
    assert call(ROOT + "Z", token="team") == {"deployment": initial}
    for v in ("1.00.0", "1.2", "1.1000000000.0", "1.2.0\n", 120):
        release(v, status=422, error="validation_failed")
    release("1.9.0", package="-bad", status=422, error="validation_failed")
    for day in (-1, True, "1"):
        release("1.9.0", day, status=422, error="validation_failed")
    release("1.9.0", status=422, key=None, error="validation_failed")
    release("1.9.0", status=422, key="x"*201, error="validation_failed")
    first = release("1.9.0", key="record")
    assert first == {"release": dict(package="lib", version="1.9.0", day=0)}
    release("1.9.0", 170, status=409, error="already_released")
    release("1.10.0")
    release("0.0.0", package="aux")
    lib = dict(package="lib", version="1.9.0")
    aux = dict(package="aux", version="0.0.0")
    scan("Z", 1, [lib, lib], status=422, error="validation_failed")
    scan("Z", 1, [dict(lib, extra=0)], status=422, error="validation_failed")
    refused = scan("Z", 1, [dict(lib, version="5.0.0")], key="unknown",
                   status=409, error="unknown_release")
    assert scan("Z", 1, [lib, aux]) == {
        "deployment": dict(initial, packages=[aux, lib], last_scan_day=1)}
    for index, (severity, delay) in enumerate([(90, 7), (89, 30), (69, 90), (39, 180)]):
        advisory = dict(advisory_id=f"A{index}", package="lib", severity=severity,
                        likelihood=1000, day=2,
                        ranges=[dict(introduced="1.9.0", fixed="1.10.0")])
        if index == 0:
            for invalid in [dict(advisory, ranges=[]), dict(advisory, severity=101),
                            dict(advisory, likelihood=-1), dict(advisory, advisory_id="!"),
                            dict(advisory, ranges=[dict(introduced="2.0.0", fixed="1.0.0")])]:
                call("/advisories", 422, "feed", invalid, error="validation_failed")
        posted = call("/advisories", 201, "feed", advisory)
        expected = {key: value for key, value in advisory.items() if key != "day"}
        assert posted == {"advisory": dict(expected, published_day=2, exploited_day=None)}
        rows = call("/exposures")["exposures"]
        assert rows[index] == dict(deployment_id="Z", advisory_id=f"A{index}", **lib,
                                   opened_day=2, fix_by=2+delay, exploited=False, overdue=False)
    call("/advisories", 409, "feed", advisory, error="already_exists")
    call("/advisories", 201, "feed", dict(advisory, advisory_id="early", package="future",
                                          ranges=[dict(introduced=None, fixed=None)]))
    scan("a", 2, [lib])
    all_rows = call("/exposures")["exposures"]
    assert [(r["deployment_id"], r["advisory_id"]) for r in all_rows] == [
        (d, f"A{i}") for d in ("Z", "a") for i in range(4)]
    assert call("/exposures?deployment_id=Z", token="team") == {
        "exposures": all_rows[:4], "has_more": False}
    assert call("/exposures?limit=1&after=Z/A3") == {
        "exposures": all_rows[4:5], "has_more": True}
    call("/exposures?deployment_id=a", 404, "team", error="not_found")
    for query in ("limit=0", "limit=501", "after=Z/A0/extra"):
        call("/exposures?" + query, 422, error="validation_failed")
    flagged = call("/advisories/A0/exploited", 200, "feed", {"day": 3})
    assert flagged["advisory"]["exploited_day"] == 3
    assert call("/advisories/A0") == flagged
    call("/advisories/A0/exploited", 409, "feed", {"day": 17}, error="already_exploited")
    call(ROOT + "Z/changes", 422, body={"day": 4}, error="validation_failed")
    changed = call(ROOT + "Z/changes", body={"day": 4, "criticality": 5, "windows": [0, 2]})
    assert changed["deployment"] == dict(initial, criticality=5, windows=[0, 2],
                                         packages=[aux, lib], last_scan_day=1)
    assert call("/exposures")["exposures"][0]["fix_by"] == 9
    call("/plans", 422, body={"day": 7, "slots": 1001}, error="validation_failed")
    plan = call("/plans", 201, body={"day": 7, "slots": 1})
    assert plan == {"plan": {"day": 7, "slots": 1, "upgrades": [
        dict(deployment_id="Z", package="lib", version="1.10.0")]}}
    call("/plans", 409, body={"day": 7, "slots": 0}, error="already_planned")
    assert call(ROOT + "Z") == changed
    call("/plans", 201, body={"day": 9, "slots": 0})
    assert call("/summary") == dict(day=9, open_exposures=8, overdue=0,
                                   exploited_open=2, risk=9*(900+89+69+39))
    call("/plans", 201, body={"day": 10, "slots": 0})
    assert call("/summary") == dict(day=10, open_exposures=8, overdue=2,
                                   exploited_open=2, risk=9*(4500+89+69+39))
    scan("Z", 10, [dict(lib, version="1.10.0")])
    assert not call("/exposures?deployment_id=Z")["exposures"]
    scan("Z", 11, [lib])
    assert call("/exposures")["exposures"][0]["fix_by"] == 18
    scan("Z", 11, [])
    assert call(ROOT + "Z")["deployment"]["packages"] == []
    release("1.9.0", 1, status=409, error="stale_time")
    release("5.0.0", 11)
    assert scan("Z", 1, [dict(lib, version="5.0.0")], key="unknown",
                status=409, error="unknown_release") == refused
    assert call("/tokens", body={"team_id":"T", "token":"new-team", "day":11}) == {
        "token": {"team_id":"T", "day":11}}
    rotated = call("/tokens", body={"role":"feed", "token":"new-feed", "day":11})
    assert "new-feed" not in json.dumps(rotated)
    assert call(ROOT + "Z", token="new-team") == call(ROOT + "Z")
    call(ROOT + "Z", 401, "team", error="unauthenticated")
    release("1.9.0", status=401, error="unauthenticated")
    assert release("1.9.0", token="new-feed", key="record") == first
    release("1.9.0", 1, token="new-feed", key="record", status=409,
            error="idempotency_key_reuse")
    call("/advisories/A0/exploited", 409, "new-feed", {"day": 1}, key="record",
         error="idempotency_key_reuse")
    call("/tokens", 409, body={"team_id":"T", "token":"feed", "day":11}, error="token_taken")
    call("/tokens", 404, body={"team_id":"missing", "token":"fresh", "day":11}, error="not_found")
    call("/tokens", 422, body={"team_id":"T", "role":"feed", "token":"fresh", "day":11},
         error="validation_failed")
    summary = call("/summary")
    subprocess.run(RESTART, shell=True, check=True)
    ready()
    assert call("/summary") == summary
    assert release("1.9.0", token="new-feed", key="record") == first
    exported = call("/_test/export", token=None)
    call("/_test/import", 422, None, {"foreign": True}, error="validation_failed")
    assert call("/summary") == summary
    call("/_test/reset", 204, None, RESET)
    assert call("/summary") == dict(day=0, open_exposures=0, overdue=0, exploited_open=0, risk=0)
    call("/_test/import", 204, None, exported)
    assert call("/summary") == summary
    assert release("1.9.0", token="new-feed", key="record") == first
    assert scan("Z", 1, [dict(lib, version="5.0.0")], key="unknown",
                status=409, error="unknown_release") == refused


def concurrent():
    call("/_test/reset", 204, None, RESET)
    day = 2**53 + 1
    barrier = threading.Barrier(50)

    def worker(_):
        barrier.wait(timeout=10)
        return release("1.0.0", day, key="same")

    with ThreadPoolExecutor(max_workers=50) as executor:
        results = list(executor.map(worker, range(50)))
    assert all(result == results[0] for result in results)
    assert results[0]["release"]["day"] == day
    release("1.0.1", day-1, status=409, error="stale_time")
    assert call("/summary")["day"] == day


def volume():
    fleet = dict(RESET, teams=[dict(team_id=f"T{i}", token=f"team{i}") for i in range(20)],
                 deployments=[dict(deployment_id=f"D{i}", team_id=f"T{i%20}",
                                   criticality=5, windows=[0]) for i in range(300)])
    call("/_test/reset", 204, None, fleet)
    for i in range(100):
        for patch in range(30):
            release(f"1.0.{patch}", package=f"p{i}")
    for i in range(600):
        call("/advisories", 201, "feed",
             dict(advisory_id=f"A{i}", package=f"p{i%100}", day=0,
                  ranges=[dict(introduced=None, fixed="1.0.1")],
                  severity=90, likelihood=0))
    for i in range(300):
        scan(f"D{i}", 0, [dict(package=f"p{(i+j)%100}", version="1.0.0")
                           for j in range(30)])
    for day in range(180):
        call("/plans", 201, body=dict(day=day, slots=0))
    assert call("/summary") == dict(day=179, open_exposures=54000, overdue=54000,
                                   exploited_open=0, risk=54000*5*90*5)
    assert len(call("/exposures")["exposures"]) == 100


if __name__ == "__main__":
    contract()
    print("HTTP contract, restart and import passed")
    concurrent()
    print("50 concurrent retries and exact day arithmetic passed")
    volume()
    print("Documented fleet and time-horizon limits passed")
