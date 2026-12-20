"""Use disposable Stage 3, Stage 1, and Stage 2 services."""
import copy
import importlib.util
import subprocess
import sys
from pathlib import Path


url, restart, legacy_one, legacy_two = sys.argv[1:]
sys.argv[1:] = [url, restart, legacy_one]
spec = importlib.util.spec_from_file_location(
    "stage_two_checks", Path(__file__).resolve().parents[1] / "stage-2" / "check.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
call, base, INVALID = prior.call, prior.base, prior.INVALID
RESET = copy.deepcopy(prior.RESET)
RESET["deployments"][0]["windows"] = list(range(7))


def prior_shape(value):
    if isinstance(value, list):
        return [prior_shape(item) for item in value]
    if isinstance(value, dict):
        return {k: prior_shape(v) for k, v in value.items() if k not in ("requires", "via")}
    return value


def inherited():
    def wrapped(path, *args, **kwargs):
        result = call(path, *args, **kwargs)
        return result if path.startswith("/_test/") else prior_shape(result)

    prior.call = wrapped
    base.call = prior.inherited
    try:
        base.contract()
        base.concurrent()
        base.volume()
        base.call = wrapped
        prior.versions()
        prior.fleet()
        prior.plans()
        prior.migrate()
    finally:
        prior.call = base.call = call


def need(package, introduced=None, fixed=None):
    return dict(package=package, range=dict(introduced=introduced, fixed=fixed))


def release(package, version, requires=None, day=0, key=None, **kw):
    row = dict(ecosystem="wren", package=package, version=version, day=day)
    if requires is not None:
        row["requires"] = requires
    if key is not None:
        kw["key"] = key
    return call("/releases", kw.pop("status", 201), "feed", row, **kw)


def scan(day, **packages):
    return base.scan("Z", day, [dict(ecosystem="wren", package=p, version=v)
                              for p, v in packages.items()])


def dependencies_and_history():
    call("/_test/reset", 204, None, RESET)
    for bad in ([need("api")], [need("lib"), need("lib")],
                [need(f"p{i}") for i in range(11)], [need("lib", "1.0", None)],
                [need("lib", "2.0.0", "1.0.0")], [dict(need("lib"), extra=1)]):
        release("api", "1.0.0", bad, **INVALID)
    assert release("api", "1.0.0", [need("lib", fixed="1.1.0")])["release"]["requires"] == [
        need("lib", fixed="1.1.0")]
    assert release("lib", "1.0.0")["release"]["requires"] == []
    release("lib", "1.1.0")
    release("lib", "2.0.0")
    release("api", "2.0.0", [need("lib", "1.1.0")])
    release("worker", "1.0.0", [need("lib", fixed="1.1.0")])
    release("worker", "2.0.0", [need("lib", "1.1.0", "2.0.0")])
    release("web", "1.0.0", [need("api"), need("lib")])
    release("loop-a", "1.0.0", [need("loop-b")])
    release("loop-b", "1.0.0", [need("loop-a")])
    prior.advisory("wren", None, "1.1.0")
    call("/advisories", 201, "feed", dict(ecosystem="wren", package="loop-a",
         day=0, advisory_id="Cycle", severity=0, likelihood=0,
         ranges=[dict(introduced=None, fixed=None)]))
    assert call("/deployments/Z?as_of=0")["deployment"]["last_scan_day"] is None
    scan(1, lib="1.0.0+scan", api="1.0.0", worker="1.0.0", web="1.0.0",
         **{"loop-a": "1.0.0", "loop-b": "1.0.0"})
    assert [r["via"] for r in call("/exposures")["exposures"]] == [["web", "worker"], []]
    for day, slots in [(1, 2), (2, 3)]:
        upgrades = call("/plans", 201, body=dict(day=day, slots=slots))["plan"]["upgrades"]
        if slots == 2:
            assert upgrades == []
        else:
            assert len(upgrades) == 3
            assert all(r["deployment_id"] == "Z" and r["ecosystem"] == "wren" for r in upgrades)
            assert {r["package"]: r["version"] for r in upgrades} == {
                "api":"2.0.0", "lib":"1.1.0", "worker":"2.0.0"}
    before = call("/deployments/Z?as_of=1")
    call("/deployments/Z/changes", body=dict(day=3, criticality=5, windows=[0, 4]))
    scan(3, lib="1.0.0", api="1.0.0")
    call("/advisories/A/exploited", 200, "feed", {"day":4})
    call("/plans", 201, body={"day":9, "slots":0})
    scan(10, lib="1.1.0", api="2.0.0")
    assert not call("/exposures")["exposures"]
    assert call("/deployments/Z?as_of=1", token="team") == before
    changed = call("/deployments/Z?as_of=3")["deployment"]
    assert (changed["criticality"], changed["windows"], changed["last_scan_day"]) == (5, [0, 4], 3)
    old = call("/exposures?as_of=1&ecosystem=wren&limit=1")
    assert old == {"exposures": [dict(deployment_id="Z", advisory_id="A", ecosystem="wren",
        package="lib", version="1.0.0+scan", via=["web", "worker"], opened_day=1,
        fix_by=8, exploited=False, overdue=False)], "has_more": True}
    assert call("/exposures?as_of=3&deployment_id=Z")["exposures"][0]["via"] == ["api"]
    assert call("/exposures?as_of=9")["exposures"][0]["overdue"] is True
    assert call("/summary?as_of=1") == dict(day=1, open_exposures=2, overdue=0,
                                           exploited_open=0, risk=270)
    assert call("/summary?as_of=8") == dict(day=8, open_exposures=1, overdue=0,
                                           exploited_open=1, risk=4500)
    assert call("/summary?as_of=9") == dict(day=9, open_exposures=1, overdue=1,
                                           exploited_open=1, risk=22500)
    for path in ("/summary", "/exposures", "/deployments/Z"):
        for bad in ("-1", "11", "1.5", "x"):
            call(path + "?as_of=" + bad, **INVALID)
    subprocess.run(restart, shell=True, check=True)
    base.ready()
    assert call("/exposures?as_of=1&ecosystem=wren&limit=1") == old


def migrate():
    base.URL = legacy_two
    try:
        call("/_test/reset", 204, None, RESET)
        response = release("lib", "1.0.0", day=4, key="old")
        scan(4, lib="1.0.0")
        exported = call("/_test/export", token=None)
    finally:
        base.URL = url
    call("/_test/import", 204, None, exported)
    assert release("lib", "1.0.0", day=4, key="old") == response
    assert call("/deployments/Z?as_of=4")["deployment"]["packages"] == [
        dict(ecosystem="wren", package="lib", version="1.0.0")]
    for path in ("/summary", "/exposures", "/deployments/Z"):
        call(path + "?as_of=3", **INVALID)
    assert release("lib", "2.0.0", day=5)["release"]["requires"] == []


if __name__ == "__main__":
    inherited()
    dependencies_and_history()
    migrate()
    print("Stage 3 HTTP checks passed")
