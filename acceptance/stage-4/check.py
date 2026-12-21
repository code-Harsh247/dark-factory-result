"""Run with Stage 4 URL, restart command, and a disposable Stage 3 URL."""
import importlib.util
import subprocess
import sys
from pathlib import Path


url, restart, legacy = sys.argv[1:]
sys.argv[1:] = [url, restart]
spec = importlib.util.spec_from_file_location(
    "stage_one", Path(__file__).resolve().parents[1] / "stage-1" / "check.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
call = base.call
INVALID = {"status": 422, "error": "validation_failed"}
A = "/advisories/A"
VULNERABLE = [{"package": "lib", "version": "1.0.0"}]
FIXED = [{"package": "lib", "version": "2.0.0"}]


def advisory(day=1, **kw):
    return call("/advisories", 201, "feed", dict(advisory_id="A", package="lib", day=day,
                ranges=[dict(introduced=None, fixed="2.0.0")], severity=75, likelihood=0), **kw)


def exposure(as_of, known=None):
    query = f"?as_of={as_of}" + (f"&known={known}" if known is not None else "")
    return call("/exposures" + query)["exposures"]


def revisions():
    base.ready()
    call("/_test/reset", 204, None, base.RESET)
    base.release("1.0.0")
    base.release("2.0.0")
    row = advisory()["advisory"]
    assert row["amended_day"] is None and row["withdrawn_day"] is None
    base.scan("Z", 16, VULNERABLE)
    base.scan("Z", 1, VULNERABLE, status=409, error="stale_time")
    base.scan("Z", 2, FIXED)
    base.scan("Z", 2, VULNERABLE)
    assert call("/deployments/Z")["deployment"]["last_scan_day"] == 16
    assert not exposure(2, 15)
    assert not exposure(1)
    past = exposure(2, 16)[0]
    assert past["opened_day"] == 2 and past["fix_by"] == 32
    assert not past["exploited"] and past["accepted_until"] is None
    call(A + "/exploited", 422, "feed", {"day":17, "since":18}, error="validation_failed")
    call(A + "/exploited", 409, "feed", {"day":17, "since":0}, error="before_publication")
    assert call(A + "/exploited", 200, "feed", {"day":17, "since":3})["advisory"]["exploited_day"] == 3
    assert exposure(3)[0]["exploited"] and not exposure(3, 16)[0]["exploited"]
    change = {"day":18, "severity":90}
    call(A + "/amendments", 422, "feed", {"day":18}, error="validation_failed")
    call(A + "/amendments", 422, "feed", change, key=None, error="validation_failed")
    amended = call(A + "/amendments", 200, "feed", change, key="amend")
    assert amended["advisory"]["amended_day"] == 18 and amended["advisory"]["severity"] == 90
    assert call(A) == amended
    assert exposure(17)[0]["fix_by"] == 32
    live = exposure(18)[0]
    assert live["fix_by"] == 9 and live["overdue"] and live["opened_day"] == 2
    narrow = dict(day=19, ranges=[dict(introduced="2.0.0", fixed=None)])
    call(A + "/amendments", 200, "feed", narrow)
    assert not exposure(19)
    call(A + "/amendments", 200, "feed", dict(day=19, ranges=row["ranges"]))
    assert exposure(19)[0]["opened_day"] == 19
    assert exposure(19)[0]["fix_by"] == 26
    call(A + "/withdrawal", 422, "feed", {"day":20, "severity":70}, error="validation_failed")
    withdrawn = call(A + "/withdrawal", 200, "feed", {"day":20}, key="withdraw")
    assert withdrawn["advisory"]["withdrawn_day"] == 20
    assert not exposure(20) and exposure(19)
    assert call(A + "/withdrawal", 200, "feed", {"day":20}, key="withdraw") == withdrawn
    assert call(A + "/amendments", 200, "feed", change, key="amend") == amended
    for endpoint, body in [("withdrawal", {"day":20}), ("exploited", {"day":20}),
                           ("amendments", {"day":20, "severity":70})]:
        call(A + "/" + endpoint, 409, "feed", body, error="withdrawn")
    for path in ("/exposures", "/summary"):
        for query in ("known=3", "as_of=3&known=2", "as_of=3&known=21", "as_of=3&known=1.5"):
            call(path + "?" + query, **INVALID)
    assert call("/summary?as_of=3&known=16")["risk"] == 225
    assert call("/summary?as_of=3&known=17")["risk"] == 2250
    subprocess.run(restart, shell=True, check=True)
    base.ready()
    assert exposure(2, 16) == [past] and not exposure(2, 15)


def acceptances():
    call("/_test/reset", 204, None, base.RESET)
    base.release("1.0.0")
    base.release("2.0.0")
    advisory(0)
    call(A + "/amendments", 200, "feed", {"day":0, "severity":90})
    base.scan("Z", 0, VULNERABLE)
    body = dict(deployment_id="Z", advisory_id="A", day=14, until=15)
    call("/acceptances", 404, "other", body, error="not_found")
    call("/acceptances", 422, "team", dict(body, until=13), error="validation_failed")
    call("/acceptances", 409, "team", dict(body, advisory_id="bad"), error="not_exposed")
    expected = {"acceptance":dict(deployment_id="Z", advisory_id="A", until=15, **{"from":14})}
    assert call("/acceptances", 201, "team", body, key="accept") == expected
    call("/acceptances", 201, "ops", dict(body, until=17))
    assert exposure(13)[0]["overdue"]
    assert exposure(14)[0]["accepted_until"] == 17 and not exposure(14)[0]["overdue"]
    assert call("/summary") == dict(day=14, open_exposures=1, overdue=0, exploited_open=0, risk=0)
    call("/plans", 201, body={"day":14, "slots":1})
    call("/plans", 201, body={"day":17, "slots":0})
    assert exposure(17)[0]["accepted_until"] == 17
    plan = call("/plans", 201, body={"day":21, "slots":1})["plan"]
    assert plan["upgrades"] == [dict(deployment_id="Z", package="lib", ecosystem="plain", version="2.0.0")]
    assert call("/summary")["risk"] == 1350 and exposure(21)[0]["accepted_until"] is None
    assert call("/deployments/Z")["deployment"]["last_scan_day"] == 0
    assert call("/acceptances", 201, "team", body, key="accept") == expected


def migrate():
    base.URL = legacy
    try:
        call("/_test/reset", 204, None, base.RESET)
        base.release("1.0.0")
        base.scan("Z", 1, VULNERABLE)
        response = advisory(2, key="legacy")
        exported = call("/_test/export", token=None)
    finally:
        base.URL = url
    call("/_test/import", 204, None, exported)
    assert advisory(2, key="legacy") == response
    assert exposure(2)[0]["accepted_until"] is None
    assert call(A)["advisory"]["amended_day"] is None
    base.scan("Z", 1, [], status=409, error="stale_time")
    assert exposure(1) == []
    call("/exposures?as_of=1&known=1", **INVALID)
    assert exposure(2, 2) == exposure(2)
    base.scan("Z", 2, [])
    assert not exposure(2)


if __name__ == "__main__":
    revisions()
    acceptances()
    migrate()
    print("Stage 4 HTTP checks passed")
