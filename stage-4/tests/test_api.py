"""Unit checks of the service, in process, against the stage-1 requirements: the API,
boundary values, and an independent check of every plan against rules 3 and 4 of spec §1
on random fleets."""
from __future__ import annotations

import itertools
import json
import pathlib
import random
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.core import Service  # noqa: E402
from app.rules import parse_version  # noqa: E402
from app.versions import order  # noqa: E402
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
    assert plan["upgrades"] == [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.10.0"}]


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
    assert release(api, "1.0.0") == (201, {"release": {"ecosystem": "plain", "package": "libz", "version": "1.0.0",
                                                       "day": 0, "requires": []}})
    assert code(release(api, "1.0.0")) == (409, "already_released")


def test_advisory_lifecycle(api):
    created = advise(api, day=3)
    assert created == (201, {"advisory": {
        "advisory_id": "A1", "ecosystem": "plain", "package": "libz",
        "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75,
        "likelihood": 100, "published_day": 3, "exploited_day": None,
        "amended_day": None, "withdrawn_day": None}})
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
        "packages": [{"ecosystem": "plain", "package": "aaa", "version": "2.0.0"},
                     {"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], "last_scan_day": 4}
    assert scan(api, "d1", day=5)[1]["deployment"]["packages"] == []


def test_exposure_open_close_reopen(api):
    for v in ("1.0.0", "1.1.0", "1.2.0"):
        release(api, v)
    scan(api, "d1", day=1, libz="1.0.0")
    advise(api, day=2, severity=95)
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert rows == [{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "plain",
                     "package": "libz",
                     "version": "1.0.0", "via": ["libz"], "opened_day": 2, "fix_by": 9,
                     "exploited": False, "overdue": False, "accepted_until": None}]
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
        {"deployment_id": "d3", "ecosystem": "plain", "package": "libz", "version": "1.3.0"}]}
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


def reset(api, body):
    return api.call("POST", "/_test/reset", body=body)


def fleet_with(**deployment):
    body = json.loads(json.dumps(FLEET))
    body["deployments"][0].update(deployment)
    return body


# ---- ids and names (R6) ------------------------------------------------------------------

def test_ids_of_64_characters_are_valid(api):
    long_id = "D" * 64
    body = json.loads(json.dumps(FLEET))
    body["teams"][0]["team_id"] = "T" * 64
    body["deployments"][0].update(deployment_id=long_id, team_id="T" * 64)
    body["deployments"][2]["team_id"] = "T" * 64
    assert reset(api, body)[0] == 204
    assert api.get(f"/deployments/{long_id}", "ops")[0] == 200
    assert advise(api, advisory_id="A" * 64)[0] == 201
    assert release(api, "1.0.0", package="p" * 64)[0] == 201


def test_ids_of_65_characters_are_invalid(api):
    assert code(reset(api, fleet_with(deployment_id="D" * 65))) == (422, "validation_failed")
    assert code(advise(api, advisory_id="A" * 65)) == (422, "validation_failed")
    assert code(release(api, "1.0.0", package="p" * 65)) == (422, "validation_failed")
    assert code(advise(api, advisory_id="A/1")) == (422, "validation_failed")
    assert code(release(api, "1.0.0", package="-libz")) == (422, "validation_failed")


# ---- JSON (R7) ---------------------------------------------------------------------------

@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_non_json_constants_are_refused(api, constant):
    raw = ('{"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": %s, '
           '"fixed": "1.2.0"}], "severity": 50, "likelihood": 10, "day": 0}' % constant).encode()
    assert code(api.call("POST", "/advisories", "feed", raw=raw)) == (422, "validation_failed")
    raw = b'{"package": "libz", "version": "1.0.0", "day": %s}' % constant.encode()
    assert code(api.call("POST", "/releases", "feed", raw=raw)) == (422, "validation_failed")
    assert code(api.get("/advisories/A1", "ops")) == (404, "not_found")


def test_float_day_is_refused(api):
    assert code(api.post("/releases", "feed", {"package": "libz", "version": "1.0.0",
                                               "day": 1.0})) == (422, "validation_failed")


# ---- reset values (R8) -------------------------------------------------------------------

@pytest.mark.parametrize("change", [{"criticality": 0}, {"criticality": 6},
                                    {"criticality": True}, {"criticality": "3"},
                                    {"windows": []}, {"windows": [7]}, {"windows": [-1]},
                                    {"windows": [0, 0]}, {"windows": "0"}])
def test_reset_refuses_bad_deployment_values(api, change):
    assert code(reset(api, fleet_with(**change))) == (422, "validation_failed")


@pytest.mark.parametrize("change", [{"criticality": 1}, {"criticality": 5},
                                    {"windows": [6]}, {"windows": [6, 0, 3]}])
def test_reset_takes_boundary_values(api, change):
    assert reset(api, fleet_with(**change))[0] == 204
    record = api.get("/deployments/d1", "ops")[1]["deployment"]
    assert {k: record[k] for k in change} == change


def test_changes_refuse_bad_values(api):
    for body in ({"day": 0, "criticality": 0}, {"day": 0, "criticality": 6},
                 {"day": 0, "windows": []}, {"day": 0, "criticality": 3, "x": 1}):
        assert code(api.post("/deployments/d1/changes", "ops", body)) == \
            (422, "validation_failed"), body


# ---- advisory ranges (R5, R12, R18) ------------------------------------------------------

def test_ten_ranges_are_accepted_and_eleven_refused(api):
    ten = [{"introduced": f"{i}.0.0", "fixed": f"{i}.1.0"} for i in range(10)]
    assert advise(api, advisory_id="A10", ranges=ten)[0] == 201
    eleven = [{"introduced": f"{i}.0.0", "fixed": f"{i}.1.0"} for i in range(11)]
    assert code(advise(api, advisory_id="A11", ranges=eleven)) == (422, "validation_failed")
    assert code(api.get("/advisories/A11", "ops")) == (404, "not_found")


def test_every_range_of_an_advisory_counts(api):
    for v in ("1.0.0", "2.0.0", "2.5.0", "3.0.0"):
        release(api, v)
    ranges = [{"introduced": None, "fixed": "1.5.0"}, {"introduced": "2.0.0", "fixed": "2.5.0"},
              {"introduced": "3.0.0", "fixed": None}]
    advise(api, ranges=ranges)
    scan(api, "d1", libz="2.0.0")          # inside the second range only
    scan(api, "d2", libz="3.0.0")          # inside the third range only
    scan(api, "d3", libz="2.5.0")          # between ranges: fixed is exclusive
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert [(r["deployment_id"], r["version"]) for r in rows] == [("d1", "2.0.0"),
                                                                  ("d2", "3.0.0")]
    # publication also checks every range
    advise(api, advisory_id="A2", ranges=[{"introduced": "9.0.0", "fixed": "9.1.0"},
                                          {"introduced": "2.5.0", "fixed": "3.0.0"}])
    rows = api.get("/exposures?deployment_id=d3", "ops")[1]["exposures"]
    assert [r["advisory_id"] for r in rows] == ["A2"]


def test_range_endpoints(api):
    for v in ("1.0.0", "1.2.0"):
        release(api, v)
    advise(api, ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}])
    scan(api, "d1", libz="1.0.0")          # introduced is inclusive
    scan(api, "d2", libz="1.2.0")          # fixed is exclusive
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert [r["deployment_id"] for r in rows] == ["d1"]


# ---- paging (R19) ------------------------------------------------------------------------

@pytest.mark.parametrize("count,limit", [(1, 1), (3, 3), (2, 1), (5, 2), (100, 100), (101, 100)])
def test_has_more_is_exact(api, count, limit):
    release(api, "1.0.0")
    scan(api, "d1", libz="1.0.0")
    for i in range(count):
        advise(api, advisory_id=f"A{i:03}")
    seen, after = [], None
    while True:
        query = f"?limit={limit}" + (f"&after={after}" if after else "")
        page = api.get("/exposures" + query, "ops")[1]
        seen += page["exposures"]
        assert len(page["exposures"]) == min(limit, count - len(seen) + len(page["exposures"]))
        if not page["has_more"]:
            break
        assert len(page["exposures"]) == limit
        after = f"d1/{page['exposures'][-1]['advisory_id']}"
    assert len(seen) == count
    default = api.get("/exposures", "ops")[1]
    assert len(default["exposures"]) == min(count, 100)
    assert default["has_more"] is (count > 100)


# ---- plans: rules 3 and 4 against an independent account ----------------------------------

def test_one_slot_plan_takes_the_only_closing_upgrade(api):
    for v in ("1.0.0", "1.1.0"):
        release(api, v)
    advise(api, ranges=[{"introduced": "1.0.0", "fixed": "1.1.0"}])
    scan(api, "d1", libz="1.0.0")
    assert api.post("/plans", "ops", {"day": 0, "slots": 1})[1]["plan"]["upgrades"] == [
        {"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.1.0"}]


def check_plan(svc: Service, day: int, slots: int, upgrades: list) -> None:
    """Rules 3 and 4 of spec §1 as stage 2 counts them (slots, freezes, yanks), computed from
    the service's export, not its planner."""
    state = json.loads(svc.export())["state"]
    deployments, advisories = state["deployments"], state["advisories"]

    def at(key, v):
        return order(key.split("/")[0], v)

    yanked = {(k, at(k, v)) for k, vs in state["yanks"].items() for v in vs}
    targets = {k: [at(k, v) for v in vs if (k, at(k, v)) not in yanked]
               for k, vs in state["releases"].items()}

    def usable(deployment_id):
        d = deployments[deployment_id]
        return day % 7 in d["windows"] and not any(
            f["from"] <= day <= f["until"] for f in state["freezes"]
            if f["deployment_id"] == deployment_id)

    def inside(key, v, ranges):
        return any((r["introduced"] is None or v >= at(key, r["introduced"])) and
                   (r["fixed"] is None or v < at(key, r["fixed"])) for r in ranges)

    done, groups, plain = set(), set(), 0
    for u in upgrades:
        key = f"{u['ecosystem']}/{u['package']}"
        assert usable(u["deployment_id"]), u
        running = deployments[u["deployment_id"]]["packages"][key]
        target = at(key, u["version"])
        assert target in targets[key] and target > at(key, running), u
        assert (u["deployment_id"], key) not in done
        done.add((u["deployment_id"], key))
        if u["ecosystem"] == "plain":
            plain += 1
        else:
            groups.add((key, target))
    used = plain + len(groups)
    assert used <= slots, (used, slots)
    if used < slots:
        for deployment_id, held in state["open"].items():
            if not usable(deployment_id):
                continue
            for advisory_id, e in held.items():
                key = f"{e['ecosystem']}/{e['package']}"
                if (deployment_id, key) in done:
                    continue
                running = at(key, deployments[deployment_id]["packages"][key])
                closers = [v for v in targets.get(key, ()) if v > running and
                           not inside(key, v, advisories[advisory_id]["ranges"])]
                assert not closers, (deployment_id, advisory_id, "left out of an underfull plan")


@pytest.mark.parametrize("seed", range(12))
def test_random_plans_keep_rules_3_and_4(tmp_path, seed):
    rng = random.Random(seed)
    teams = [{"team_id": f"t{i}", "token": f"team-{i}"} for i in range(3)]
    deployments = [{"deployment_id": f"d{i:02}", "team_id": rng.choice(teams)["team_id"],
                    "criticality": rng.randint(1, 5),
                    "windows": sorted(rng.sample(range(7), rng.randint(1, 7)))}
                   for i in range(rng.randint(3, 25))]
    c = Client(Service())
    assert c.call("POST", "/_test/reset", body={
        "teams": teams, "deployments": deployments, "feed_token": "feed",
        "scanner_token": "scanner", "ops_token": "ops"})[0] == 204
    packages = [f"p{i}" for i in range(rng.randint(1, 5))]
    versions = {p: sorted({(1, rng.randint(0, 3), rng.randint(0, 5)) for _ in range(6)})
                for p in packages}
    for p, vs in versions.items():
        for v in vs:
            assert c.post("/releases", "feed", {"package": p, "version": "%d.%d.%d" % v,
                                                "day": 0})[0] == 201
    for d in deployments:
        running = {p: "%d.%d.%d" % rng.choice(versions[p]) for p in rng.sample(packages,
                                                                            rng.randint(0, len(packages)))}
        c.post(f"/deployments/{d['deployment_id']}/scans", "scanner", {
            "day": 0, "packages": [{"package": p, "version": v} for p, v in running.items()]})
    for i in range(rng.randint(1, 12)):
        p = rng.choice(packages)
        lo, hi = sorted(rng.sample(versions[p], 2)) if len(versions[p]) > 1 else (None, None)
        ranges = [{"introduced": None if lo is None or rng.random() < 0.2 else "%d.%d.%d" % lo,
                   "fixed": None if hi is None or rng.random() < 0.1 else "%d.%d.%d" % hi}]
        assert c.post("/advisories", "feed", {
            "advisory_id": f"A{i}", "package": p, "ranges": ranges,
            "severity": rng.randint(0, 100), "likelihood": rng.randint(0, 1000),
            "day": 0})[0] == 201
    for day in range(7):
        slots = rng.choice((0, 1, 2, 3, 5, 40))
        plan = c.post("/plans", "ops", {"day": day, "slots": slots})[1]["plan"]
        check_plan(c.svc, day, slots, plan["upgrades"])


# ---- the objective (R25): grouped targets beat the starting policy -------------------------

def test_default_planner_beats_the_starting_policy_on_shared_packages():
    """Two advisories on one package: the starting policy moves to the oldest closer of the
    heavier one, which the other still covers; the default closes both with one slot."""
    results = {}
    for name, policy in (("start", {"name": "baseline"}), ("default", None)):
        c = Client(Service(policy=policy))
        c.call("POST", "/_test/reset", body=FLEET)
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            release(c, v)
        advise(c, advisory_id="A1", severity=90, ranges=[{"introduced": "1.0.0",
                                                          "fixed": "1.1.0"}])
        advise(c, advisory_id="A2", severity=80, ranges=[{"introduced": "1.0.0",
                                                          "fixed": "1.2.0"}])
        scan(c, "d1", libz="1.0.0")
        upgrades = c.post("/plans", "ops", {"day": 0, "slots": 1})[1]["plan"]["upgrades"]
        scan(c, "d1", day=0, **{u["package"]: u["version"] for u in upgrades})
        results[name] = c.get("/summary", "ops")[1]["risk"]
    assert results == {"start": 3 * 80, "default": 0}


def test_spare_slots_move_lagging_packages_to_their_newest_release(api):
    """Nothing to close: a spare slot still upgrades a lagging package (rule 3 allows it),
    to the newest release no advisory covers."""
    for v in ("1.0.0", "1.1.0", "1.2.0"):
        release(api, v)
    advise(api, ranges=[{"introduced": "1.2.0", "fixed": None}])
    scan(api, "d3", libz="1.0.0")
    assert api.get("/exposures", "ops")[1]["exposures"] == []
    assert api.post("/plans", "ops", {"day": 1, "slots": 2})[1]["plan"]["upgrades"] == [
        {"deployment_id": "d3", "ecosystem": "plain", "package": "libz", "version": "1.1.0"}]
