"""Unit checks of what stage 4 adds, in process: amendments and withdrawals, exploits found
late, late scans that rewrite earlier days, reads of what was known, accepted risk, plans
that leave accepted exposures alone, and taking over a stage-3 export; with an independent
model of exposures by moment (spec stage 4, "Exposures over time") checked against the
service on random histories, every day and every `known`."""
from __future__ import annotations

import importlib
import importlib.util
import json
import pathlib
import random
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from app.core import Service  # noqa: E402
from app.store import Store  # noqa: E402
from app import planner  # noqa: E402
from test_api import FLEET, Client  # noqa: E402

BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))      # spec §9, restated for the checks


def due(opened_day, severity):
    return opened_day + next(days for floor, days in BANDS if severity >= floor)


@pytest.fixture
def api(tmp_path):
    c = Client(Service(Store(str(tmp_path / "data"), sync=False)))
    assert c.call("POST", "/_test/reset", body=FLEET)[0] == 204
    c.folder = tmp_path / "data"
    return c


def code(answer):
    status, payload = answer
    return status, (payload or {}).get("error", {}).get("code")


def ok(answer, status=200):
    assert answer[0] == status, answer
    return answer[1]


def release(api, version, package="libz", day=0):
    ok(api.post("/releases", "feed", {"package": package, "version": version, "day": day}), 201)


def advise(api, advisory_id="A1", fixed="1.1.0", day=0, severity=50, package="libz",
           introduced=None):
    return ok(api.post("/advisories", "feed", {
        "advisory_id": advisory_id, "package": package,
        "ranges": [{"introduced": introduced, "fixed": fixed}], "severity": severity,
        "likelihood": 10, "day": day}), 201)["advisory"]


def scan(api, deployment_id, day, key="auto", **running):
    return api.post(f"/deployments/{deployment_id}/scans", "scanner", {
        "day": day, "packages": [{"package": p, "version": v} for p, v in running.items()]},
        key=key)


def rows(api, query="", token="ops"):
    limit = "" if "limit=" in query else "limit=500&"
    return ok(api.get(f"/exposures?{limit}{query}", token))["exposures"]


def pairs(listed):
    return [(r["deployment_id"], r["opened_day"], r["fix_by"]) for r in listed]


def summary(api, query=""):
    return ok(api.get(f"/summary?{query}", "ops"))


@pytest.fixture
def libz(api):
    """libz 1.0.0-1.3.0; A1 (severity 50) covers versions below 1.1.0; d3 runs 1.0.0 from
    day 0."""
    for version in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
        release(api, version)
    advise(api)
    ok(scan(api, "d3", 0, libz="1.0.0"))
    return api


# ---- amendments and withdrawals -------------------------------------------------------------

def test_amendment_requests_are_checked_before_they_change_anything(libz):
    before = ok(libz.get("/advisories/A1", "ops"))
    assert before["advisory"]["amended_day"] is None
    assert before["advisory"]["withdrawn_day"] is None
    assert code(libz.post("/advisories/A9/amendments", "feed", {"day": 1, "severity": 60})) \
        == (404, "not_found")
    assert code(libz.post("/advisories/A9/withdrawal", "feed", {"day": 1})) == (404, "not_found")
    assert code(libz.post("/advisories/A9/amendments", "feed", {"day": 1})) == (404, "not_found")
    assert code(libz.post("/advisories/A1/amendments", "ops", {"day": 1, "severity": 60})) \
        == (403, "forbidden")
    assert code(libz.post("/advisories/A1/withdrawal", "scanner", {"day": 1})) \
        == (403, "forbidden")
    assert code(libz.post("/advisories/A1/amendments", None, {"day": 1, "severity": 60})) \
        == (401, "unauthenticated")
    for body in ({"day": 1}, {"severity": 60}, {"day": 1, "severity": 101},
                 {"day": 1, "severity": -1}, {"day": 1, "severity": "60"},
                 {"day": 1, "severity": 60.0}, {"day": 1, "severity": True},
                 {"day": 1, "ranges": []}, {"day": 1, "ranges": None},
                 {"day": 1, "ranges": [{"introduced": "1.0", "fixed": None}]},
                 {"day": 1, "ranges": [{"introduced": None}]},
                 {"day": 1, "severity": 60, "likelihood": 5},
                 {"day": -1, "severity": 60}, {"day": 1.0, "severity": 60}, [], "x"):
        assert code(libz.post("/advisories/A1/amendments", "feed", body)) \
            == (422, "validation_failed"), body
    # each field is checked whatever else the amendment carries
    good_ranges = [{"introduced": None, "fixed": "1.2.0"}]
    for severity in (101, -1, "60", 60.0, True, None):
        body = {"day": 1, "ranges": good_ranges, "severity": severity}
        assert code(libz.post("/advisories/A1/amendments", "feed", body)) \
            == (422, "validation_failed"), body
    for ranges in ([], None, [{"introduced": "1.0", "fixed": None}], [{"introduced": None}],
                   [{"introduced": "1.2.0", "fixed": "1.1.0"}], "1.0.0"):
        body = {"day": 1, "ranges": ranges, "severity": 60}
        assert code(libz.post("/advisories/A1/amendments", "feed", body)) \
            == (422, "validation_failed"), body
    for body in ({}, {"day": 1, "severity": 60}, {"day": "1"}, {"day": None}):
        assert code(libz.post("/advisories/A1/withdrawal", "feed", body)) \
            == (422, "validation_failed"), body
    assert code(libz.post("/advisories/A1/amendments", "feed", {"day": 1, "severity": 60},
                          key=None)) == (422, "validation_failed")
    assert code(libz.post("/advisories/A1/withdrawal", "feed", {"day": 1}, key=None)) \
        == (422, "validation_failed")
    assert ok(libz.get("/advisories/A1", "ops")) == before
    release(libz, "2.0.0", day=5)
    assert code(libz.post("/advisories/A1/amendments", "feed", {"day": 4, "severity": 60})) \
        == (409, "stale_time")
    assert code(libz.post("/advisories/A1/withdrawal", "feed", {"day": 4})) \
        == (409, "stale_time")
    assert ok(libz.get("/advisories/A1", "ops")) == before
    assert pairs(rows(libz)) == [("d3", 0, 90)]


def test_an_amendment_moves_what_is_covered_and_when_it_is_due(libz):
    ok(scan(libz, "d1", 2, libz="1.1.0"))
    amended = ok(libz.post("/advisories/A1/amendments", "feed", {
        "day": 3, "ranges": [{"introduced": None, "fixed": "1.2.0"}], "severity": 95}))
    assert amended["advisory"] == {**ok(libz.get("/advisories/A1", "ops"))["advisory"]}
    assert amended["advisory"]["ranges"] == [{"introduced": None, "fixed": "1.2.0"}]
    assert (amended["advisory"]["severity"], amended["advisory"]["amended_day"],
            amended["advisory"]["withdrawn_day"]) == (95, 3, None)
    assert pairs(rows(libz)) == [("d1", 3, due(3, 95)), ("d3", 0, due(0, 95))]
    assert pairs(rows(libz, "as_of=2")) == [("d3", 0, due(0, 50))]
    assert pairs(rows(libz, "as_of=3")) == pairs(rows(libz))
    # a severity alone keeps the ranges; fix-by days follow the severity of the day read
    again = ok(libz.post("/advisories/A1/amendments", "feed", {"day": 5, "severity": 30}))
    assert again["advisory"]["ranges"] == [{"introduced": None, "fixed": "1.2.0"}]
    assert again["advisory"]["amended_day"] == 5
    assert pairs(rows(libz)) == [("d1", 3, due(3, 30)), ("d3", 0, due(0, 30))]
    assert pairs(rows(libz, "as_of=4")) == [("d1", 3, due(3, 95)), ("d3", 0, due(0, 95))]
    assert summary(libz, "as_of=4")["risk"] == 3 * 95 + 1 * 95
    assert summary(libz)["risk"] == 3 * 30 + 1 * 30
    # narrowing to nothing closes both; widening again opens new exposures
    ok(libz.post("/advisories/A1/amendments", "feed", {
        "day": 6, "ranges": [{"introduced": None, "fixed": "1.0.0"}]}))
    assert rows(libz) == [] and summary(libz)["open_exposures"] == 0
    ok(libz.post("/advisories/A1/amendments", "feed", {
        "day": 9, "ranges": [{"introduced": "1.0.0", "fixed": "1.1.0"}], "severity": 75}))
    assert pairs(rows(libz)) == [("d3", 9, due(9, 75))]
    assert rows(libz, "as_of=7") == []
    assert pairs(rows(libz, "as_of=5")) == [("d1", 3, due(3, 30)), ("d3", 0, due(0, 30))]
    # an amendment and a scan on the same day are taken in the order they were accepted
    ok(scan(libz, "d3", 9, libz="1.1.0"))
    ok(libz.post("/advisories/A1/amendments", "feed", {
        "day": 9, "ranges": [{"introduced": None, "fixed": "1.2.0"}]}))
    assert pairs(rows(libz)) == [("d1", 9, due(9, 75)), ("d3", 9, due(9, 75))]


def test_a_withdrawal_ends_an_advisory_for_good(libz):
    ok(scan(libz, "d1", 1, libz="1.0.0"))
    gone = libz.post("/advisories/A1/withdrawal", "feed", {"day": 4}, key="w")
    record = ok(gone)["advisory"]
    assert (record["withdrawn_day"], record["amended_day"]) == (4, None)
    assert ok(libz.get("/advisories/A1", "ops"))["advisory"] == record
    assert rows(libz) == [] and summary(libz)["open_exposures"] == 0
    assert pairs(rows(libz, "as_of=3")) == [("d1", 1, 91), ("d3", 0, 90)]
    assert rows(libz, "as_of=4") == []
    assert libz.post("/advisories/A1/withdrawal", "feed", {"day": 4}, key="w") == gone
    assert code(libz.post("/advisories/A1/withdrawal", "feed", {"day": 4})) == (409, "withdrawn")
    assert code(libz.post("/advisories/A1/amendments", "feed", {"day": 4, "severity": 9})) \
        == (409, "withdrawn")
    assert code(libz.post("/advisories/A1/exploited", "feed", {"day": 4})) == (409, "withdrawn")
    assert code(libz.post("/advisories/A1/exploited", "feed", {"day": 4, "since": 0})) \
        == (409, "withdrawn")
    ok(scan(libz, "d2", 5, libz="1.0.0"))
    assert rows(libz) == []
    assert code(libz.post("/acceptances", "ops", {"deployment_id": "d1", "advisory_id": "A1",
                                                  "until": 9, "day": 5})) \
        == (409, "not_exposed")
    # a refused request on a withdrawn advisory does not raise the day
    assert code(libz.post("/advisories/A1/exploited", "feed", {"day": 30})) == (409, "withdrawn")
    assert summary(libz)["day"] == 5


# ---- exploits found late --------------------------------------------------------------------

def test_an_exploit_flag_may_say_since_when(libz):
    advise(libz, "A2", day=4)
    for since in (5, -1, 2.0, True, "2", None, [2]):
        assert code(libz.post("/advisories/A2/exploited", "feed", {"day": 4, "since": since})) \
            == (422, "validation_failed"), since
    assert code(libz.post("/advisories/A2/exploited", "feed", {"day": 4, "since": 3})) \
        == (409, "before_publication")
    assert ok(libz.get("/advisories/A2", "ops"))["advisory"]["exploited_day"] is None
    flagged = ok(libz.post("/advisories/A1/exploited", "feed", {"day": 4, "since": 2}))
    assert flagged["advisory"]["exploited_day"] == 2
    assert code(libz.post("/advisories/A1/exploited", "feed", {"day": 4, "since": 3})) \
        == (409, "already_exploited")
    assert [r["exploited"] for r in rows(libz, "as_of=1")] == [False]
    assert [r["exploited"] for r in rows(libz, "as_of=2")] == [True]
    assert summary(libz, "as_of=1")["exploited_open"] == 0
    assert summary(libz, "as_of=2")["exploited_open"] == 1
    assert summary(libz, "as_of=2")["risk"] == 1 * 50 * 10
    assert ok(libz.post("/advisories/A2/exploited", "feed", {"day": 4, "since": 4})) \
        ["advisory"]["exploited_day"] == 4
    advise(libz, "A3", day=6)
    assert ok(libz.post("/advisories/A3/exploited", "feed", {"day": 7})) \
        ["advisory"]["exploited_day"] == 7


def test_an_exploit_since_day_0_is_day_0(libz):
    flagged = ok(libz.post("/advisories/A1/exploited", "feed", {"day": 1, "since": 0}))
    assert flagged["advisory"]["exploited_day"] == 0
    assert ok(libz.get("/advisories/A1", "ops"))["advisory"]["exploited_day"] == 0
    assert [r["exploited"] for r in rows(libz, "as_of=0")] == [True]
    assert summary(libz, "as_of=0")["exploited_open"] == 1
    restarted = Client(Service(Store(str(libz.folder), sync=False)))
    assert ok(restarted.get("/advisories/A1", "ops"))["advisory"]["exploited_day"] == 0


# ---- late scans -----------------------------------------------------------------------------

def test_a_late_scan_rewrites_only_the_days_until_the_next_scan(libz):
    release(libz, "1.0.0", package="libq", day=20)
    assert code(scan(libz, "d1", 5, libz="1.0.0")) == (409, "stale_time")
    assert code(libz.post("/releases", "feed", {"package": "libq", "version": "1.1.0",
                                                "day": 19})) == (409, "stale_time")
    ok(scan(libz, "d1", 6, libz="1.0.0"))
    assert pairs(rows(libz, "deployment_id=d1")) == [("d1", 6, 96)]
    ok(scan(libz, "d1", 10, libz="1.1.0"))
    assert rows(libz, "deployment_id=d1") == []
    assert pairs(rows(libz, "as_of=9&deployment_id=d1")) == [("d1", 6, 96)]
    ok(scan(libz, "d1", 7, libz="1.1.0"))      # accepted after the day-10 scan, dated before it
    assert [pairs(rows(libz, f"as_of={d}&deployment_id=d1")) for d in range(5, 11)] == \
        [[], [("d1", 6, 96)], [], [], [], []]
    ok(scan(libz, "d1", 8, libz="1.0.0"))
    assert [pairs(rows(libz, f"as_of={d}&deployment_id=d1")) for d in range(5, 11)] == \
        [[], [("d1", 6, 96)], [], [("d1", 8, 98)], [("d1", 8, 98)], []]
    record = ok(libz.get("/deployments/d1", "ops"))["deployment"]
    assert (record["last_scan_day"], record["packages"]) == (
        10, [{"ecosystem": "plain", "package": "libz", "version": "1.1.0"}])
    then = ok(libz.get("/deployments/d1?as_of=8", "ops"))["deployment"]
    assert (then["last_scan_day"], then["packages"]) == (
        8, [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
    then = ok(libz.get("/deployments/d1?as_of=5", "ops"))["deployment"]
    assert (then["last_scan_day"], then["packages"]) == (None, [])
    assert summary(libz, "as_of=8")["open_exposures"] == 2
    assert summary(libz)["open_exposures"] == 1
    # the latest scan by day decides what runs now, whatever the order they came in
    ok(scan(libz, "d2", 20, libz="1.0.0"))
    ok(scan(libz, "d2", 12, libz="1.1.0"))
    assert pairs(rows(libz, "deployment_id=d2")) == [("d2", 20, 110)]
    assert ok(libz.get("/deployments/d2", "ops"))["deployment"]["last_scan_day"] == 20
    # two late scans of one day: the one accepted last holds at the end of that day
    ok(scan(libz, "d2", 13, libz="1.0.0"))
    ok(scan(libz, "d2", 13, libz="1.1.0"))
    assert rows(libz, "as_of=13&deployment_id=d2") == []
    # a late scan that is repeated with its key gives the same answer and changes nothing
    first = scan(libz, "d3", 15, key="late", libz="1.1.0")
    assert scan(libz, "d3", 15, key="late", libz="1.1.0") == first
    assert pairs(rows(libz, "as_of=14&deployment_id=d3")) == [("d3", 0, 90)]
    assert rows(libz, "as_of=15&deployment_id=d3") == []


def test_a_late_scan_can_open_an_exposure_to_an_advisory_published_after_it(libz):
    release(libz, "1.0.0", package="libq", day=10)
    advise(libz, "Q1", package="libq", fixed=None, day=12, severity=80)
    ok(scan(libz, "d1", 4, libq="1.0.0"))
    assert pairs(rows(libz, "deployment_id=d1")) == [("d1", 12, 42)]
    assert rows(libz, "as_of=11&deployment_id=d1") == []
    assert ok(libz.get("/deployments/d1?as_of=4", "ops"))["deployment"]["last_scan_day"] == 4


# ---- reading what was known -----------------------------------------------------------------

def test_known_reads_a_day_as_it_was_known_then(libz):
    release(libz, "1.0.0", package="libq", day=20)
    ok(scan(libz, "d1", 6, libz="1.0.0"))
    ok(libz.post("/advisories/A1/exploited", "feed", {"day": 20, "since": 3}))
    for query in ("known=20", "as_of=6&known=5", "as_of=6&known=21", "as_of=6&known=x",
                  "as_of=6&known=", "as_of=6&known=-1", "as_of=6&known=6.0",
                  "as_of=21&known=21", "as_of=x&known=20"):
        for path in ("/exposures", "/summary"):
            assert code(libz.get(f"{path}?{query}", "ops")) == (422, "validation_failed"), \
                (path, query)
    assert pairs(rows(libz, "as_of=6&known=19")) == [("d3", 0, 90)]
    assert [r["exploited"] for r in rows(libz, "as_of=6&known=19")] == [False]
    assert pairs(rows(libz, "as_of=6&known=6")) == [("d3", 0, 90)]
    assert pairs(rows(libz, "as_of=6&known=20")) == [("d1", 6, 96), ("d3", 0, 90)]
    assert rows(libz, "as_of=6&known=20") == rows(libz, "as_of=6")
    assert [r["exploited"] for r in rows(libz, "as_of=6&known=20")] == [True, True]
    assert summary(libz, "as_of=6&known=19") == {
        "day": 6, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 50}
    assert summary(libz, "as_of=6&known=20") == summary(libz, "as_of=6") == {
        "day": 6, "open_exposures": 2, "overdue": 0, "exploited_open": 2,
        "risk": 3 * 50 * 10 + 1 * 50 * 10}
    # a request on the day after `known` is the first that is not known
    release(libz, "1.1.0", package="libq", day=21)
    ok(scan(libz, "d2", 7, libz="1.0.0"))
    assert pairs(rows(libz, "as_of=7&known=20")) == [("d1", 6, 96), ("d3", 0, 90)]
    assert pairs(rows(libz, "as_of=7&known=21")) == [("d1", 6, 96), ("d2", 7, 97),
                                                     ("d3", 0, 90)]
    # paging and filters work with known as without
    assert pairs(rows(libz, "as_of=7&known=21&after=d1/A1&limit=1")) == [("d2", 7, 97)]
    assert pairs(rows(libz, "as_of=7&known=20&deployment_id=d3", token="tok-t1")) \
        == [("d3", 0, 90)]


# ---- accepted risk --------------------------------------------------------------------------

def test_an_acceptance_is_checked_and_answered(libz):
    body = {"deployment_id": "d3", "advisory_id": "A1", "until": 20, "day": 5}
    first = libz.post("/acceptances", "tok-t1", body, key="acc")
    assert first == (201, {"acceptance": {"deployment_id": "d3", "advisory_id": "A1",
                                          "from": 5, "until": 20}})
    assert libz.post("/acceptances", "tok-t1", body, key="acc") == first
    assert code(libz.post("/acceptances", "tok-t1", {**body, "until": 30}, key="acc")) \
        == (409, "idempotency_key_reuse")
    assert code(libz.post("/acceptances", "tok-t2", body)) == (404, "not_found")
    assert code(libz.post("/acceptances", "ops", {**body, "deployment_id": "d9"})) \
        == (404, "not_found")
    assert code(libz.post("/acceptances", "tok-t2", {**body, "deployment_id": "d9"})) \
        == (404, "not_found")
    assert code(libz.post("/acceptances", "ops", {**body, "advisory_id": "A9"})) \
        == (409, "not_exposed")
    assert code(libz.post("/acceptances", "tok-t1", {**body, "deployment_id": "d1"})) \
        == (409, "not_exposed")
    for role in ("feed", "scanner"):
        assert code(libz.post("/acceptances", role, body)) == (403, "forbidden")
    assert code(libz.post("/acceptances", None, body)) == (401, "unauthenticated")
    for bad in ({**body, "until": 4}, {**body, "until": -1}, {**body, "until": 20.0},
                {**body, "until": None}, {**body, "until": True},
                {k: v for k, v in body.items() if k != "until"},
                {k: v for k, v in body.items() if k != "advisory_id"},
                {**body, "from": 5}, {**body, "advisory_id": ""},
                {**body, "deployment_id": "x" * 65}, {**body, "day": -1}):
        assert code(libz.post("/acceptances", "ops", bad)) == (422, "validation_failed"), bad
    assert code(libz.post("/acceptances", "ops", body, key=None)) == (422, "validation_failed")
    assert code(libz.post("/acceptances", "ops", {**body, "day": 4})) == (409, "stale_time")
    same = ok(libz.post("/acceptances", "ops", {**body, "until": 5}), 201)
    assert same["acceptance"] == {"deployment_id": "d3", "advisory_id": "A1", "from": 5,
                                  "until": 5}


def test_an_accepted_exposure_weighs_nothing_and_is_not_overdue(libz):
    ok(libz.post("/acceptances", "tok-t1", {"deployment_id": "d3", "advisory_id": "A1",
                                            "until": 20, "day": 5}), 201)
    assert [r["accepted_until"] for r in rows(libz)] == [20]
    assert [r["accepted_until"] for r in rows(libz, "as_of=4")] == [None]
    assert summary(libz)["risk"] == 0 and summary(libz)["open_exposures"] == 1
    assert summary(libz, "as_of=4")["risk"] == 50
    ok(libz.post("/acceptances", "ops", {"deployment_id": "d3", "advisory_id": "A1",
                                         "until": 30, "day": 6}), 201)
    assert [r["accepted_until"] for r in rows(libz)] == [30]
    assert [r["accepted_until"] for r in rows(libz, "as_of=5")] == [20]
    release(libz, "2.0.0", day=100)
    assert [(r["accepted_until"], r["overdue"]) for r in rows(libz)] == [(None, True)]
    assert summary(libz) == {"day": 100, "open_exposures": 1, "overdue": 1,
                             "exploited_open": 0, "risk": 50 * 5}
    ok(libz.post("/acceptances", "tok-t1", {"deployment_id": "d3", "advisory_id": "A1",
                                            "until": 120, "day": 100}), 201)
    assert [(r["accepted_until"], r["overdue"]) for r in rows(libz)] == [(120, False)]
    assert summary(libz) == {"day": 100, "open_exposures": 1, "overdue": 0,
                             "exploited_open": 0, "risk": 0}
    assert summary(libz, "as_of=99")["overdue"] == 1
    assert summary(libz, "as_of=20")["risk"] == 0
    # an acceptance stays with its deployment and advisory: a new exposure later is covered
    ok(scan(libz, "d3", 101, libz="1.1.0"))
    assert code(libz.post("/acceptances", "ops", {"deployment_id": "d3", "advisory_id": "A1",
                                                  "until": 130, "day": 101})) \
        == (409, "not_exposed")
    ok(scan(libz, "d3", 102, libz="1.0.0"))
    assert [(r["opened_day"], r["accepted_until"]) for r in rows(libz)] == [(102, 120)]


def accepting_fleet(api):
    assert api.call("POST", "/_test/reset", body={
        **FLEET, "deployments": [
            {"deployment_id": "hi", "team_id": "t1", "criticality": 5,
             "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "lo", "team_id": "t1", "criticality": 1,
             "windows": [0, 1, 2, 3, 4, 5, 6]}]})[0] == 204
    for version in ("1.0.0", "1.1.0"):
        release(api, version)
    advise(api, severity=60)
    for d in ("hi", "lo"):
        ok(scan(api, d, 0, libz="1.0.0"))


def moved(answer):
    return sorted((u["deployment_id"], u["version"]) for u in ok(answer, 201)["plan"]["upgrades"])


def test_plans_leave_an_accepted_exposure_alone(api):
    accepting_fleet(api)
    assert moved(api.post("/plans", "ops", {"day": 1, "slots": 1})) == [("hi", "1.1.0")]
    ok(api.post("/acceptances", "ops", {"deployment_id": "hi", "advisory_id": "A1",
                                        "until": 300, "day": 2}), 201)
    assert moved(api.post("/plans", "ops", {"day": 2, "slots": 1})) == [("lo", "1.1.0")]
    assert planner.baseline(api.svc, 2, 2) == [
        {"deployment_id": "lo", "ecosystem": "plain", "package": "libz", "version": "1.1.0"}]
    # an acceptance that has run out no longer counts
    ok(scan(api, "lo", 3, libz="1.1.0"))
    release(api, "1.0.0", package="other", day=301)
    assert moved(api.post("/plans", "ops", {"day": 301, "slots": 1})) == [("hi", "1.1.0")]


def test_a_plan_is_not_carried_out_until_a_scan_says_so(api):
    accepting_fleet(api)
    assert moved(api.post("/plans", "ops", {"day": 1, "slots": 2})) == [("hi", "1.1.0"),
                                                                       ("lo", "1.1.0")]
    assert summary(api)["open_exposures"] == 2
    ok(scan(api, "hi", 2, libz="1.1.0"))
    ok(scan(api, "lo", 2, libz="1.0.0"))     # this upgrade failed
    assert pairs(rows(api)) == [("lo", 0, 90)]
    assert moved(api.post("/plans", "ops", {"day": 2, "slots": 2})) == [("lo", "1.1.0")]


def test_a_team_that_carried_out_none_of_its_upgrades_waits_its_turn(api):
    assert api.call("POST", "/_test/reset", body={
        **FLEET, "deployments": [
            {"deployment_id": d, "team_id": team, "criticality": criticality,
             "windows": [0, 1, 2, 3, 4, 5, 6]}
            for d, team, criticality in (("a1", "t1", 5), ("a2", "t1", 5), ("b1", "t2", 2))]})[0] \
        == 204
    for version in ("1.0.0", "1.1.0"):
        release(api, version)
    advise(api, severity=60)
    for d in ("a1", "a2", "b1"):
        ok(scan(api, d, 0, libz="1.0.0"))
    assert moved(api.post("/plans", "ops", {"day": 1, "slots": 2})) == [("a1", "1.1.0"),
                                                                       ("a2", "1.1.0")]
    # neither upgrade is reported: team t1 seems unable to carry out upgrades for now
    assert moved(api.post("/plans", "ops", {"day": 2, "slots": 1})) == [("b1", "1.1.0")]
    # once one of them is reported, the team is no longer taken to be unable to upgrade
    ok(scan(api, "a1", 3, libz="1.1.0"))
    release(api, "1.0.0", package="other", day=3)
    assert moved(api.post("/plans", "ops", {"day": 3, "slots": 1})) == [("a2", "1.1.0")]


# ---- restarts, exports and imports ----------------------------------------------------------

def stage_4_history(api):
    """A history with every stage-4 request in it, and the reads to compare afterwards."""
    for version in ("1.0.0", "1.1.0", "1.2.0"):
        release(api, version)
    advise(api)
    advise(api, "A2", fixed="1.2.0", severity=85)
    ok(scan(api, "d1", 1, libz="1.0.0"))
    ok(scan(api, "d3", 2, libz="1.1.0"))
    ok(api.post("/advisories/A2/amendments", "feed", {"day": 3, "severity": 95}))
    ok(api.post("/acceptances", "tok-t1", {"deployment_id": "d1", "advisory_id": "A1",
                                           "until": 30, "day": 3}, key="acc"), 201)
    release(api, "1.0.0", package="libq", day=12)
    ok(scan(api, "d2", 4, libz="1.0.0"))
    ok(scan(api, "d1", 3, libz="1.1.0"))
    ok(api.post("/advisories/A1/exploited", "feed", {"day": 12, "since": 2}))
    ok(api.post("/advisories/A1/withdrawal", "feed", {"day": 13}, key="wd"))
    ok(api.post("/advisories/A2/amendments", "feed", {
        "day": 14, "ranges": [{"introduced": "1.1.0", "fixed": "1.2.0"}]}, key="am"))


def reads(api):
    seen = [rows(api), summary(api), ok(api.get("/advisories/A1", "ops")),
            ok(api.get("/advisories/A2", "ops"))]
    for day in range(15):
        seen += [rows(api, f"as_of={day}"), summary(api, f"as_of={day}"),
                 [ok(api.get(f"/deployments/{d}?as_of={day}", "ops")) for d in ("d1", "d2", "d3")]]
        for known in range(day, 15):
            seen += [rows(api, f"as_of={day}&known={known}"),
                     summary(api, f"as_of={day}&known={known}")]
    return seen


def test_a_restart_and_an_export_keep_every_stage_4_request(api):
    stage_4_history(api)
    before = reads(api)
    replies = [api.post("/acceptances", "tok-t1", {"deployment_id": "d1", "advisory_id": "A1",
                                                   "until": 30, "day": 3}, key="acc"),
               api.post("/advisories/A1/withdrawal", "feed", {"day": 13}, key="wd"),
               api.post("/advisories/A2/amendments", "feed", {
                   "day": 14, "ranges": [{"introduced": "1.1.0", "fixed": "1.2.0"}]}, key="am")]
    restarted = Client(Service(Store(str(api.folder), sync=False)))
    assert reads(restarted) == before
    moved_in = Client(Service())
    assert moved_in.call("POST", "/_test/import", raw=api.svc.export())[0] == 204
    assert json.loads(api.svc.export())["version"] == 4
    for other in (restarted, moved_in):
        assert reads(other) == before
        assert [other.post("/acceptances", "tok-t1", {
            "deployment_id": "d1", "advisory_id": "A1", "until": 30, "day": 3}, key="acc"),
                other.post("/advisories/A1/withdrawal", "feed", {"day": 13}, key="wd"),
                other.post("/advisories/A2/amendments", "feed", {
                    "day": 14, "ranges": [{"introduced": "1.1.0", "fixed": "1.2.0"}]},
                    key="am")] == replies
        assert code(other.post("/releases", "feed", {"package": "libq", "version": "1.1.0",
                                                     "day": 13})) == (409, "stale_time")
        ok(scan(other, "d2", 1, libz="1.1.0"))
        assert rows(other, "as_of=1&known=14") == rows(other, "as_of=1") != rows(api, "as_of=1")


def load(stage: int):
    """An accepted earlier service, loaded from `../stage-N` under its own name."""
    folder = HERE.parent / f"stage-{stage}" / "app"
    name = f"stage{stage}app"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, folder / "__init__.py", submodule_search_locations=[str(folder)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return importlib.import_module(f"{name}.core").Service()


def test_a_stage_3_export_continues_here():  # pylint: disable=too-many-statements
    old = Client(load(3))
    assert old.call("POST", "/_test/reset", body=FLEET)[0] == 204
    for version in ("1.0.0", "1.1.0", "1.2.0"):
        release(old, version)
    body = {"day": 2, "packages": [{"package": "libz", "version": "1.0.0"}]}
    first = old.post("/deployments/d1/scans", "scanner", body, key="scan")
    assert first[0] == 200
    advise(old, day=3)
    ok(scan(old, "d3", 4, libz="1.0.0"))
    ok(old.post("/deployments/d1/changes", "ops", {"day": 5, "criticality": 4}))
    release(old, "1.0.0", package="libq", day=6)
    document = old.svc.export()
    assert json.loads(document)["version"] == 3
    new = Client(Service())
    assert new.call("POST", "/_test/import", raw=document)[0] == 204

    def plus(listed):
        return [{**r, "accepted_until": None} for r in listed]
    assert rows(new) == plus(rows(old))
    assert summary(new) == summary(old)
    advisory = ok(old.get("/advisories/A1", "ops"))["advisory"]
    assert ok(new.get("/advisories/A1", "ops"))["advisory"] == {
        **advisory, "amended_day": None, "withdrawn_day": None}
    for day in range(7):
        assert rows(new, f"as_of={day}") == plus(rows(old, f"as_of={day}")), day
        assert summary(new, f"as_of={day}") == summary(old, f"as_of={day}"), day
        for d in ("d1", "d2", "d3"):
            assert new.get(f"/deployments/{d}?as_of={day}", "ops") == \
                old.get(f"/deployments/{d}?as_of={day}", "ops"), (d, day)
    assert new.post("/deployments/d1/scans", "scanner", body, key="scan") == first
    # the document's last day is the floor for scans and for `known`
    assert code(scan(new, "d2", 5, libz="1.0.0")) == (409, "stale_time")
    assert code(new.get("/exposures?as_of=4&known=5", "ops")) == (422, "validation_failed")
    assert code(new.get("/summary?as_of=4&known=5", "ops")) == (422, "validation_failed")
    assert rows(new, "as_of=4&known=6") == rows(new, "as_of=4")
    ok(scan(new, "d2", 6, libz="1.0.0"))
    assert pairs(rows(new, "deployment_id=d2")) == [("d2", 6, 96)]
    # the quarter continues with everything stage 4 adds
    release(new, "1.0.0", package="libr", day=10)
    ok(scan(new, "d2", 7, libz="1.1.0"))
    assert rows(new, "deployment_id=d2") == []
    assert pairs(rows(new, "as_of=6&deployment_id=d2")) == [("d2", 6, 96)]
    ok(new.post("/advisories/A1/amendments", "feed", {"day": 10, "severity": 95}))
    assert pairs(rows(new)) == [("d1", 3, due(3, 95)), ("d3", 4, due(4, 95))]
    assert pairs(rows(new, "as_of=4")) == [("d1", 3, 93), ("d3", 4, 94)]
    ok(new.post("/acceptances", "tok-t1", {"deployment_id": "d1", "advisory_id": "A1",
                                           "until": 12, "day": 10}), 201)
    assert summary(new)["risk"] == 1 * 95
    assert pairs(rows(new, "as_of=7&known=9")) == [("d1", 3, 93), ("d2", 6, 96),
                                                   ("d3", 4, 94)]
    assert pairs(rows(new, "as_of=7&known=10")) == [("d1", 3, 93), ("d3", 4, 94)]
    # and goes round again with its past
    again = Client(Service())
    assert again.call("POST", "/_test/import", raw=new.svc.export())[0] == 204
    for day in range(11):
        assert rows(again, f"as_of={day}") == rows(new, f"as_of={day}"), day
    assert code(scan(again, "d2", 5, libz="1.0.0")) == (409, "stale_time")
    assert code(again.get("/exposures?as_of=4&known=5", "ops")) == (422, "validation_failed")


@pytest.mark.parametrize("stage", [1, 2])
def test_older_exports_still_import(stage):
    old = Client(load(stage))
    assert old.call("POST", "/_test/reset", body=FLEET)[0] == 204
    release(old, "1.0.0")
    ok(scan(old, "d1", 2, libz="1.0.0"))
    advise(old, day=5)
    new = Client(Service())
    assert new.call("POST", "/_test/import", raw=old.svc.export())[0] == 204
    assert pairs(rows(new)) == [("d1", 5, 95)]
    assert code(scan(new, "d2", 4, libz="1.0.0")) == (409, "stale_time")
    assert code(new.get("/exposures?as_of=5&known=4", "ops")) == (422, "validation_failed")
    ok(new.post("/advisories/A1/withdrawal", "feed", {"day": 6}))
    assert rows(new) == []


# ---- an independent model of exposures by moment --------------------------------------------

VERSIONS = [f"1.{n}.0" for n in range(5)]
CRITICALITY = {d["deployment_id"]: d["criticality"] for d in FLEET["deployments"]}


def covered(version, ranges):
    n = VERSIONS.index(version)
    return any((r["introduced"] is None or n >= VERSIONS.index(r["introduced"])) and
               (r["fixed"] is None or n < VERSIONS.index(r["fixed"])) for r in ranges)


def model_view(log, as_of, known=None):
    """{(deployment, advisory): (version, opened_day, fix_by)} at the end of `as_of`, from
    the accepted requests in `log` (in the order they were accepted), restricted with `known`
    to those accepted before the first with a day greater than `known`."""
    if known is not None:
        log = log[:next((i for i, r in enumerate(log) if r[0] > known), len(log))]
    running, advisories, opened = {}, {}, {}
    for day, kind, data in sorted(log, key=lambda r: r[0]):     # sort is stable: (day, order)
        if day > as_of:
            break
        if kind == "scan":
            running[data["d"]] = data["running"]
        elif kind == "advise":
            advisories[data["a"]] = {**data, "live": True}
        elif kind == "amend":
            advisories[data["a"]].update({k: v for k, v in data.items() if k != "a"})
        elif kind == "withdraw":
            advisories[data["a"]]["live"] = False
        now = {(d, a) for d, packages in running.items() for a, adv in advisories.items()
               if adv["live"] and adv["package"] in packages and
               covered(packages[adv["package"]], adv["ranges"])}
        opened = {pair: opened.get(pair, day) for pair in now}
    return {(d, a): (running[d][advisories[a]["package"]], day0,
                     due(day0, advisories[a]["severity"]))
            for (d, a), day0 in opened.items()}


def random_ranges(rng):
    found = []
    for _ in range(rng.randint(1, 2)):
        low = rng.choice([None, *VERSIONS[:-1]])
        start = 0 if low is None else VERSIONS.index(low) + 1
        found.append({"introduced": low, "fixed": rng.choice([None, *VERSIONS[start:]])})
    return found


@pytest.mark.parametrize("seed", range(8))
def test_random_histories_match_a_model_of_moments(seed):  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    rng = random.Random(seed)
    api = Client(Service())
    assert api.call("POST", "/_test/reset", body=FLEET)[0] == 204
    for package in ("libz", "libq"):
        for version in VERSIONS:
            release(api, version, package=package)
    log, high, day, names, gone = [], 0, 0, [], set()
    for step in range(160):
        pick = rng.random()
        if pick < 0.15:
            day += rng.randint(1, 3)
            continue
        if pick < 0.55:
            d = rng.choice(["d1", "d2", "d3"])
            when = rng.randint(max(0, high - 16), day)
            running = {p: rng.choice(VERSIONS) for p in ("libz", "libq") if rng.random() < 0.8}
            answer = scan(api, d, when, **running)
            if when < high - 14:
                assert code(answer) == (409, "stale_time"), (step, when, high)
                continue
            ok(answer)
            log.append((when, "scan", {"d": d, "running": running}))
            high = max(high, when)
            continue
        if pick < 0.7 or not names:
            a = f"A{len(names)}"
            data = {"a": a, "package": rng.choice(["libz", "libq"]),
                    "ranges": random_ranges(rng), "severity": rng.randint(0, 100)}
            ok(api.post("/advisories", "feed", {
                "advisory_id": a, "package": data["package"], "ranges": data["ranges"],
                "severity": data["severity"], "likelihood": 10, "day": day}), 201)
            names.append(a)
            log.append((day, "advise", data))
        elif pick < 0.92:
            a = rng.choice(names)
            change = rng.choice([{"ranges": random_ranges(rng)},
                                 {"severity": rng.randint(0, 100)},
                                 {"ranges": random_ranges(rng), "severity": rng.randint(0, 100)}])
            answer = api.post(f"/advisories/{a}/amendments", "feed", {"day": day, **change})
            if a in gone:
                assert code(answer) == (409, "withdrawn")
                continue
            ok(answer)
            log.append((day, "amend", {"a": a, **change}))
        else:
            a = rng.choice(names)
            answer = api.post(f"/advisories/{a}/withdrawal", "feed", {"day": day})
            if a in gone:
                assert code(answer) == (409, "withdrawn")
                continue
            ok(answer)
            gone.add(a)
            log.append((day, "withdraw", {"a": a}))
        high = day
        if step % 10 == 0:
            want = model_view(log, high)
            assert {(r["deployment_id"], r["advisory_id"]): (r["version"], r["opened_day"],
                                                             r["fix_by"])
                    for r in rows(api)} == want, step

    def seen(listed):
        return {(r["deployment_id"], r["advisory_id"]): (r["version"], r["opened_day"],
                                                         r["fix_by"]) for r in listed}
    assert seen(rows(api)) == model_view(log, high)
    for as_of in range(high + 1):
        want = model_view(log, as_of)
        assert seen(rows(api, f"as_of={as_of}")) == want, as_of
        got = summary(api, f"as_of={as_of}")
        assert got["open_exposures"] == len(want)
        assert got["risk"] == sum(
            CRITICALITY[d] * severity_of(log, a, as_of) * (5 if as_of > fix else 1)
            for (d, a), (_, _, fix) in want.items()), as_of
        for known in range(as_of, high + 1):
            assert seen(rows(api, f"as_of={as_of}&known={known}")) == \
                model_view(log, as_of, known), (as_of, known)


def severity_of(log, advisory_id, as_of):
    severity = None
    for day, kind, data in sorted(log, key=lambda r: r[0]):
        if day > as_of:
            break
        if kind in ("advise", "amend") and data["a"] == advisory_id and "severity" in data:
            severity = data["severity"]
    return severity
