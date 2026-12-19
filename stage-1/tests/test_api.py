"""Unit checks of the service, in process, against the stage-1 requirements."""
from __future__ import annotations

import itertools
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.core import Service  # noqa: E402
from app.store import Store  # noqa: E402

FLEET = {
    "teams": [{"team_id": "t1", "token": "tok-t1"}, {"team_id": "t2", "token": "tok-t2"}],
    "deployments": [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0]},
        {"deployment_id": "d2", "team_id": "t2", "criticality": 5, "windows": [0, 3]},
        {"deployment_id": "d3", "team_id": "t1", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
    ],
    "feed_token": "feed", "scanner_token": "scanner", "ops_token": "ops",
}
KEYS = itertools.count()


class Client:
    def __init__(self, svc):
        self.svc = svc

    def call(self, method, path, token=None, body=None, key="auto", raw=None):
        headers = {}
        if token is not None:
            headers["authorization"] = f"Bearer {token}"
        if method == "POST" and key is not None:
            headers["idempotency-key"] = f"k{next(KEYS)}" if key == "auto" else key
        data = raw if raw is not None else (b"" if body is None else json.dumps(body).encode())
        status, payload = self.svc.handle(method, path, headers, data)
        return status, (json.loads(payload) if isinstance(payload, bytes) else json.loads(json.dumps(payload))) if payload is not None else None

    def post(self, path, token, body, key="auto"):
        return self.call("POST", path, token, body, key)

    def get(self, path, token):
        return self.call("GET", path, token)


@pytest.fixture
def api(tmp_path):
    svc = Service(Store(str(tmp_path / "data"), sync=False))
    c = Client(svc)
    assert c.call("POST", "/_test/reset", body=FLEET)[0] == 204
    c.folder = tmp_path / "data"
    return c


def release(api, version, day=0, package="libz"):
    return api.post("/releases", "feed", {"package": package, "version": version, "day": day})


def advise(api, advisory_id="A1", day=0, **extra):
    body = {"advisory_id": advisory_id, "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 75, "likelihood": 100, "day": day, **extra}
    return api.post("/advisories", "feed", body)


def scan(api, deployment_id, day=0, **running):
    return api.post(f"/deployments/{deployment_id}/scans", "scanner",
                    {"day": day, "packages": [{"package": p, "version": v}
                                              for p, v in sorted(running.items())]})


def code(answer):
    return answer[0], (answer[1] or {}).get("error", {}).get("code")


# ---- basics ------------------------------------------------------------------------------

def test_health(api):
    assert api.get("/health", None)[0] == 200


def test_auth_and_permissions(api):
    assert code(api.get("/summary", None)) == (401, "unauthenticated")
    assert code(api.get("/summary", "nope")) == (401, "unauthenticated")
    assert code(api.get("/summary", "feed")) == (403, "forbidden")
    assert code(api.post("/releases", "ops", {"package": "a", "version": "1.0.0", "day": 0})) \
        == (403, "forbidden")
    assert api.get("/deployments/d1", "tok-t1")[0] == 200
    assert code(api.get("/deployments/d1", "tok-t2")) == (404, "not_found")
    assert code(api.get("/deployments/d1", "scanner")) == (403, "forbidden")
    assert code(api.get("/deployments/zz", "ops")) == (404, "not_found")


def test_versions_are_strict(api):
    for bad in ("1.0", "01.0.0", "1.0.0-rc", "1.0.0 ", "1.0.1234567890", "a.b.c", 1, None, "1..0"):
        assert code(release(api, bad)) == (422, "validation_failed"), bad
    assert release(api, "0.0.0")[0] == 201
    assert release(api, "999999999.0.0")[0] == 201


def test_numeric_version_order(api):
    for v in ("1.9.0", "1.10.0"):
        release(api, v)
    assert advise(api, ranges=[{"introduced": None, "fixed": "1.10.0"}])[0] == 201
    scan(api, "d1", libz="1.9.0")
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert [r["advisory_id"] for r in rows] == ["A1"]
    plan = api.post("/plans", "ops", {"day": 0, "slots": 3})[1]["plan"]
    assert plan["upgrades"] == [{"deployment_id": "d1", "package": "libz", "version": "1.10.0"}]


def test_unknown_fields_and_types(api):
    assert code(api.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0,
                                               "x": 1})) == (422, "validation_failed")
    assert code(api.post("/releases", "feed", {"package": "libz", "version": "1.0.0",
                                               "day": True})) == (422, "validation_failed")
    assert code(api.post("/releases", "feed", {"package": "libz", "version": "1.0.0",
                                               "day": -1})) == (422, "validation_failed")
    assert code(api.post("/releases", "feed", {"package": "Libz", "version": "1.0.0",
                                               "day": 0})) == (422, "validation_failed")
    assert code(api.call("POST", "/releases", "feed", raw=b"{not json")) == \
        (422, "validation_failed")
    assert code(advise(api, ranges=[{"introduced": "1.0.0"}])) == (422, "validation_failed")
    assert code(advise(api, ranges=[{"introduced": "1.2.0", "fixed": "1.2.0"}])) == \
        (422, "validation_failed")
    assert code(advise(api, ranges=[])) == (422, "validation_failed")
    assert code(advise(api, severity=101)) == (422, "validation_failed")
    assert code(advise(api, likelihood=1001)) == (422, "validation_failed")
    assert code(advise(api, ranges=[{"introduced": None, "fixed": None, "z": 1}])) == \
        (422, "validation_failed")


def test_idempotency_key_required(api):
    assert code(api.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0},
                         key=None)) == (422, "validation_failed")
    assert code(api.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0},
                         key="x" * 201)) == (422, "validation_failed")
    assert api.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0},
                    key="x" * 200)[0] == 201


# ---- days ---------------------------------------------------------------------------------

def test_stale_time(api):
    assert release(api, "1.0.0", day=5)[0] == 201
    assert code(release(api, "1.1.0", day=4)) == (409, "stale_time")
    assert api.get("/summary", "ops")[1]["day"] == 5
    assert release(api, "1.1.0", day=5)[0] == 201


def test_refusal_does_not_raise_day(api):
    release(api, "1.0.0", day=1)
    assert code(release(api, "1.0.0", day=9)) == (409, "already_released")
    assert api.get("/summary", "ops")[1]["day"] == 1


# ---- idempotency ------------------------------------------------------------------------

def test_replay_and_reuse(api):
    body = {"package": "libz", "version": "1.0.0", "day": 2}
    first = api.post("/releases", "feed", body, key="K")
    assert first[0] == 201
    assert api.post("/releases", "feed", body, key="K") == first
    assert code(api.post("/releases", "feed", {**body, "version": "1.1.0"}, key="K")) == \
        (409, "idempotency_key_reuse")
    assert code(api.post("/advisories/A1/exploited", "feed", {"day": 2}, key="K")) == \
        (404, "not_found")
    # replay before stale_time
    release(api, "1.1.0", day=7)
    assert api.post("/releases", "feed", body, key="K") == first


def test_replayed_refusal(api):
    release(api, "1.0.0")
    refused = release(api, "1.0.0")
    assert refused[0] == 409
    again = api.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0},
                     key="R")
    assert again[0] == 409
    assert api.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0},
                    key="R") == again


def test_keys_scoped_to_caller_and_survive_new_token(api):
    body = {"package": "libz", "version": "1.0.0", "day": 0}
    first = api.post("/releases", "feed", body, key="S")
    assert api.post("/tokens", "ops", {"role": "feed", "token": "feed2", "day": 0})[0] == 200
    assert code(api.post("/releases", "feed", body, key="S")) == (401, "unauthenticated")
    assert api.post("/releases", "feed2", body, key="S") == first
    # same key, another caller: independent
    assert api.post("/plans", "ops", {"day": 0, "slots": 0}, key="S")[0] == 201


# ---- tokens -------------------------------------------------------------------------------

def test_tokens(api):
    assert api.post("/tokens", "ops", {"team_id": "t1", "token": "new-t1", "day": 1}) == \
        (200, {"token": {"team_id": "t1", "day": 1}})
    assert code(api.get("/deployments/d1", "tok-t1")) == (401, "unauthenticated")
    assert api.get("/deployments/d1", "new-t1")[0] == 200
    assert code(api.post("/tokens", "ops", {"team_id": "t2", "token": "tok-t1", "day": 1})) == \
        (409, "token_taken")
    assert code(api.post("/tokens", "ops", {"team_id": "t2", "token": "ops", "day": 1})) == \
        (409, "token_taken")
    assert code(api.post("/tokens", "ops", {"team_id": "zz", "token": "q", "day": 1})) == \
        (404, "not_found")
    assert code(api.post("/tokens", "ops", {"role": "ops", "token": "q", "day": 1})) == \
        (422, "validation_failed")
    assert code(api.post("/tokens", "ops", {"role": "feed", "team_id": "t1", "token": "q",
                                            "day": 1})) == (422, "validation_failed")
    assert code(api.post("/tokens", "ops", {"token": "q", "day": 1})) == (422, "validation_failed")
    assert api.post("/tokens", "ops", {"role": "scanner", "token": "s2", "day": 1}) == \
        (200, {"token": {"role": "scanner", "day": 1}})


# ---- releases, advisories, scans, exposures -------------------------------------------------

def test_release_duplicate(api):
    assert release(api, "1.0.0") == (201, {"release": {"package": "libz", "version": "1.0.0",
                                                       "day": 0}})
    assert code(release(api, "1.0.0")) == (409, "already_released")


def test_advisory_lifecycle(api):
    created = advise(api, day=3)
    assert created == (201, {"advisory": {
        "advisory_id": "A1", "package": "libz",
        "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75,
        "likelihood": 100, "published_day": 3, "exploited_day": None}})
    assert code(advise(api, day=3)) == (409, "already_exists")
    assert api.post("/advisories/A1/exploited", "feed", {"day": 9})[1]["advisory"][
        "exploited_day"] == 9
    assert code(api.post("/advisories/A1/exploited", "feed", {"day": 9})) == \
        (409, "already_exploited")
    assert api.get("/advisories/A1", "ops")[1]["advisory"]["exploited_day"] == 9
    assert code(api.get("/advisories/A9", "ops")) == (404, "not_found")
    assert code(api.get("/advisories/A1", "tok-t1")) == (403, "forbidden")


def test_scan_rules(api):
    release(api, "1.0.0")
    assert code(scan(api, "d1", libz="1.1.0")) == (409, "unknown_release")
    assert code(api.post("/deployments/d1/scans", "scanner", {"day": 0, "packages": [
        {"package": "libz", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}]})) \
        == (422, "validation_failed")
    assert code(scan(api, "nope", libz="1.0.0")) == (404, "not_found")
    record = api.get("/deployments/d1", "ops")[1]["deployment"]
    assert record["last_scan_day"] is None and record["packages"] == []
    release(api, "2.0.0", package="aaa")
    assert scan(api, "d1", day=4, libz="1.0.0", aaa="2.0.0")[1]["deployment"] == {
        "deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0],
        "packages": [{"package": "aaa", "version": "2.0.0"},
                     {"package": "libz", "version": "1.0.0"}], "last_scan_day": 4}
    assert scan(api, "d1", day=5)[1]["deployment"]["packages"] == []


def test_exposure_open_close_reopen(api):
    for v in ("1.0.0", "1.1.0", "1.2.0"):
        release(api, v)
    scan(api, "d1", day=1, libz="1.0.0")
    advise(api, day=2, severity=95)
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert rows == [{"deployment_id": "d1", "advisory_id": "A1", "package": "libz",
                     "version": "1.0.0", "opened_day": 2, "fix_by": 9, "exploited": False,
                     "overdue": False}]
    scan(api, "d1", day=3, libz="1.1.0")      # still inside: same exposure, new version
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert (rows[0]["version"], rows[0]["opened_day"]) == ("1.1.0", 2)
    scan(api, "d1", day=4, libz="1.2.0")
    assert api.get("/exposures", "ops")[1]["exposures"] == []
    scan(api, "d1", day=10, libz="1.0.0")
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert (rows[0]["opened_day"], rows[0]["fix_by"]) == (10, 17)
    release(api, "1.3.0", day=18)
    assert api.get("/exposures", "ops")[1]["exposures"][0]["overdue"] is True


def test_fix_by_bands(api):
    release(api, "1.0.0")
    scan(api, "d1", libz="1.0.0")
    for i, (sev, days) in enumerate(((90, 7), (89, 30), (70, 30), (69, 90), (40, 90),
                                     (39, 180), (0, 180))):
        advise(api, advisory_id=f"B{i}", severity=sev, day=1)
        row = [r for r in api.get("/exposures", "ops")[1]["exposures"]
               if r["advisory_id"] == f"B{i}"][0]
        assert row["fix_by"] == 1 + days


def test_exposure_listing(api):
    release(api, "1.0.0")
    for d in ("d1", "d2", "d3"):
        scan(api, d, libz="1.0.0")
    for a in ("A2", "A1", "A3"):
        advise(api, advisory_id=a)
    every = api.get("/exposures", "ops")[1]
    assert [(r["deployment_id"], r["advisory_id"]) for r in every["exposures"]] == [
        (d, a) for d in ("d1", "d2", "d3") for a in ("A1", "A2", "A3")]
    page = api.get("/exposures?limit=4", "ops")[1]
    assert len(page["exposures"]) == 4 and page["has_more"] is True
    rest = api.get("/exposures?limit=500&after=d2/A1", "ops")[1]
    assert [(r["deployment_id"], r["advisory_id"]) for r in rest["exposures"]][0] == ("d2", "A2")
    assert rest["has_more"] is False
    assert len(api.get("/exposures", "tok-t1")[1]["exposures"]) == 6
    assert len(api.get("/exposures?deployment_id=d2", "ops")[1]["exposures"]) == 3
    assert code(api.get("/exposures?deployment_id=d2", "tok-t1")) == (404, "not_found")
    assert code(api.get("/exposures?deployment_id=dx", "ops")) == (404, "not_found")
    for bad in ("limit=0", "limit=501", "limit=x", "after=d1", "after=d1/A1/x", "after=/A1"):
        assert code(api.get(f"/exposures?{bad}", "ops")) == (422, "validation_failed"), bad
    assert code(api.get("/exposures", "feed")) == (403, "forbidden")


def test_summary_and_changes(api):
    release(api, "1.0.0")
    scan(api, "d1", libz="1.0.0")
    advise(api, severity=95)
    assert api.get("/summary", "ops")[1] == {"day": 0, "open_exposures": 1, "overdue": 0,
                                             "exploited_open": 0, "risk": 3 * 95}
    api.post("/advisories/A1/exploited", "feed", {"day": 2})
    assert api.get("/summary", "ops")[1]["risk"] == 3 * 95 * 10
    changed = api.post("/deployments/d1/changes", "ops", {"day": 8, "criticality": 5})
    assert changed[1]["deployment"]["criticality"] == 5
    summary = api.get("/summary", "ops")[1]
    assert summary == {"day": 8, "open_exposures": 1, "overdue": 1, "exploited_open": 1,
                       "risk": 5 * 95 * 10 * 5}
    assert api.get("/exposures", "ops")[1]["exposures"][0]["fix_by"] == 7
    assert code(api.post("/deployments/d1/changes", "ops", {"day": 8})) == \
        (422, "validation_failed")
    assert code(api.post("/deployments/d1/changes", "ops", {"day": 8, "windows": [1, 1]})) == \
        (422, "validation_failed")
    assert code(api.post("/deployments/d1/changes", "ops", {"day": 8, "windows": [7]})) == \
        (422, "validation_failed")
    assert api.post("/deployments/d1/changes", "ops", {"day": 8, "windows": [4, 1]})[1][
        "deployment"]["windows"] == [4, 1]


# ---- plans --------------------------------------------------------------------------------

def test_plan_rules(api):
    for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
        release(api, v)
    for d in ("d1", "d2", "d3"):
        scan(api, d, libz="1.0.0")
    advise(api, ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}])
    advise(api, advisory_id="A2", ranges=[{"introduced": "1.2.0", "fixed": "1.3.0"}])
    plan = api.post("/plans", "ops", {"day": 1, "slots": 5})[1]["plan"]
    # day 1: only d3 is in its windows; the version closes A1 and opens nothing
    assert plan == {"day": 1, "slots": 5, "upgrades": [
        {"deployment_id": "d3", "package": "libz", "version": "1.3.0"}]}
    assert code(api.post("/plans", "ops", {"day": 1, "slots": 5})) == (409, "already_planned")
    # a plan changes nothing a deployment runs
    assert api.get("/deployments/d3", "ops")[1]["deployment"]["packages"][0]["version"] == "1.0.0"
    assert api.post("/plans", "ops", {"day": 7, "slots": 0})[1]["plan"]["upgrades"] == []
    plan = api.post("/plans", "ops", {"day": 14, "slots": 2})[1]["plan"]
    assert len(plan["upgrades"]) == 2
    assert code(api.post("/plans", "ops", {"day": 15, "slots": 1001})) == \
        (422, "validation_failed")


# ---- reset, durability, transfer ------------------------------------------------------------

def test_reset_validation_changes_nothing(api):
    release(api, "1.0.0", day=3)
    bad = json.loads(json.dumps(FLEET))
    bad["deployments"][0]["team_id"] = "nobody"
    assert code(api.call("POST", "/_test/reset", body=bad)) == (422, "validation_failed")
    dup = json.loads(json.dumps(FLEET))
    dup["ops_token"] = "feed"
    assert code(api.call("POST", "/_test/reset", body=dup)) == (422, "validation_failed")
    assert api.get("/summary", "ops")[1]["day"] == 3
    assert api.call("POST", "/_test/reset", body=FLEET)[0] == 204
    assert api.get("/summary", "ops")[1]["day"] == 0


def _busy(api):
    for v in ("1.0.0", "1.1.0", "1.2.0"):
        release(api, v)
    scan(api, "d1", day=1, libz="1.0.0")
    advise(api, day=2)
    api.post("/tokens", "ops", {"team_id": "t1", "token": "t1-b", "day": 2})
    api.post("/plans", "ops", {"day": 3, "slots": 2}, key="P")


def test_restart_replays_journal(api):
    _busy(api)
    before = json.loads(api.svc.export())["state"]
    again = Client(Service(Store(str(api.folder), sync=False)))
    assert json.loads(again.svc.export())["state"] == before
    assert again.post("/plans", "ops", {"day": 3, "slots": 2}, key="P")[0] == 201
    assert code(again.post("/plans", "ops", {"day": 3, "slots": 2})) == (409, "already_planned")
    assert again.get("/deployments/d1", "t1-b")[0] == 200


def test_export_import(api, tmp_path):
    _busy(api)
    document = api.call("GET", "/_test/export")[1]
    other = Client(Service(Store(str(tmp_path / "other"), sync=False)))
    assert other.call("POST", "/_test/import", body=document)[0] == 204
    assert json.loads(other.svc.export())["state"] == json.loads(api.svc.export())["state"]
    assert other.post("/plans", "ops", {"day": 3, "slots": 2}, key="P") == \
        api.post("/plans", "ops", {"day": 3, "slots": 2}, key="P")
    assert code(other.call("POST", "/_test/import", body={"hello": 1})) == \
        (422, "validation_failed")
    tampered = json.loads(json.dumps(document))
    tampered["state"]["day"] = 99
    assert code(other.call("POST", "/_test/import", body=tampered)) == (422, "validation_failed")
    assert other.get("/summary", "ops")[1]["day"] == 3
