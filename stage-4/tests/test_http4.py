"""Stage 4 over HTTP as a separate process: amendments, a withdrawal, a late flag, late
scans and acceptances survive a kill without shutdown, with reads of the past and of what
was known. Runs against $EXPOSURE_URL when it is set, as test_http does."""
from __future__ import annotations

import httpx

from test_http import post, server  # noqa: F401  pylint: disable=unused-import

FLEET = {
    "teams": [{"team_id": "t1", "token": "tok-t1"}, {"team_id": "t2", "token": "tok-t2"}],
    "deployments": [{"deployment_id": f"d{i}", "team_id": f"t{1 + i % 2}", "criticality": 3,
                     "windows": [0, 1, 2, 3, 4, 5, 6]} for i in range(4)],
    "feed_token": "feed", "scanner_token": "scanner", "ops_token": "ops",
}
OPS = {"Authorization": "Bearer ops"}


def everything(c):
    reads = [c.get("/exposures", headers=OPS).json(), c.get("/summary", headers=OPS).json(),
             c.get("/advisories/A1", headers=OPS).json(),
             c.get("/advisories/A2", headers=OPS).json()]
    for day in range(21):
        reads += [c.get(f"/exposures?as_of={day}", headers=OPS).json(),
                  c.get(f"/deployments/d1?as_of={day}", headers=OPS).json()]
        for known in (day, 19, 20):
            if known >= day:
                reads += [c.get(f"/exposures?as_of={day}&known={known}", headers=OPS).json(),
                          c.get(f"/summary?as_of={day}&known={known}", headers=OPS).json()]
    return reads


def test_stage_4_requests_survive_a_kill(server):  # noqa: F811  pylint: disable=redefined-outer-name
    proc, url = server
    with httpx.Client(base_url=url, timeout=10) as c:
        assert c.post("/_test/reset", json=FLEET).status_code == 204
        for i, version in enumerate(("1.0.0", "1.1.0", "1.2.0")):
            assert post(c, "/releases", "feed", {"package": "libz", "version": version,
                                                 "day": 0}, f"r{i}").status_code == 201
        for advisory_id, fixed in (("A1", "1.1.0"), ("A2", "1.2.0")):
            assert post(c, "/advisories", "feed", {
                "advisory_id": advisory_id, "package": "libz",
                "ranges": [{"introduced": None, "fixed": fixed}], "severity": 60,
                "likelihood": 10, "day": 0}, advisory_id).status_code == 201
        for i in range(4):
            assert post(c, f"/deployments/d{i}/scans", "scanner", {"day": 1, "packages": [
                {"package": "libz", "version": "1.0.0"}]}, f"s{i}").status_code == 200
        replies = {
            "am": post(c, "/advisories/A1/amendments", "feed", {"day": 3, "severity": 95,
                                                                "ranges": [{"introduced": None,
                                                                            "fixed": "1.2.0"}]},
                       "am"),
            "acc": post(c, "/acceptances", "tok-t2", {"deployment_id": "d1",
                                                      "advisory_id": "A2", "until": 40,
                                                      "day": 4}, "acc"),
            "rel": post(c, "/releases", "feed", {"package": "libq", "version": "1.0.0",
                                                 "day": 20}, "rel"),
            "late": post(c, "/deployments/d1/scans", "scanner", {"day": 9, "packages": [
                {"package": "libz", "version": "1.1.0"}]}, "late"),
            "flag": post(c, "/advisories/A2/exploited", "feed", {"day": 20, "since": 6},
                         "flag"),
            "wd": post(c, "/advisories/A1/withdrawal", "feed", {"day": 20}, "wd"),
        }
        assert [r.status_code for r in replies.values()] == [200, 201, 201, 200, 200, 200]
        before = everything(c)
        assert [e["deployment_id"] for e in before[0]["exposures"]] == ["d0", "d1", "d2", "d3"]
        assert before[0]["exposures"][1]["accepted_until"] == 40
    if proc is None:
        return
    proc.kill()
    proc.start()
    with httpx.Client(base_url=url, timeout=10) as c:
        assert everything(c) == before
        for key, answer in replies.items():
            path = str(answer.request.url.path)
            again = c.post(path, content=answer.request.content,
                           headers={"Authorization": answer.request.headers["authorization"],
                                    "Idempotency-Key": key,
                                    "Content-Type": "application/json"})
            assert (again.status_code, again.json()) == (answer.status_code, answer.json()), key
        stale = post(c, "/deployments/d2/scans", "scanner", {"day": 5, "packages": []}, "old")
        assert (stale.status_code, stale.json()["error"]["code"]) == (409, "stale_time")
