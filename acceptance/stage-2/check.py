"""Run with Stage 2 URL, restart command, and a disposable Stage 1 URL."""
import copy
import importlib.util
import sys
from pathlib import Path


url, restart, legacy_url = sys.argv[1:]
sys.argv[1:] = [url, restart]
spec = importlib.util.spec_from_file_location(
    "stage_one_checks", Path(__file__).resolve().parents[1] / "stage-1" / "check.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
call = base.call
RESET = base.RESET
INVALID = dict(status=422, error="validation_failed")


def without_plain(value):
    if isinstance(value, list):
        return [without_plain(item) for item in value]
    if isinstance(value, dict):
        if "package" in value:
            assert value["ecosystem"] == "plain", value
        return {k: without_plain(v) for k, v in value.items() if k != "ecosystem"}
    return value


def inherited(path, *args, **kwargs):
    result = call(path, *args, **kwargs)
    return result if path.startswith("/_test/") else without_plain(result)


def release(ecosystem, version, **kw):
    package = kw.pop("package", "lib")
    return call("/releases", kw.pop("status", 201), "feed",
                dict(ecosystem=ecosystem, package=package, version=version, day=0), **kw)


def advisory(ecosystem, intro, fixed, identifier="A", **kw):
    return call("/advisories", kw.pop("status", 201), "feed",
                dict(ecosystem=ecosystem, package="lib", day=0, advisory_id=identifier,
                     severity=90, likelihood=0, ranges=[dict(introduced=intro, fixed=fixed)]), **kw)


def versions():
    call("/_test/reset", 204, None, RESET)
    for eco, invalid in [
        ("plain", ["1.0", "1.01.0"]),
        ("wren", ["1.0.0-01", "1.0.0-rc..1", "1.0.0+" + "a"*59]),
        ("heron", ["1.2.3.4.5.6", "1.0rc01", "1.0.dev1.post2"]),
        ("crane", ["a1", "1-2-3", "1.1234567890"]),
        ("bad", ["1.0.0"]),
    ]:
        for version in invalid:
            release(eco, version, **INVALID)
    for eco, older, newer in [
        ("plain", "1.9.0", "1.10.0"),
        ("wren", "1.0.0-rc", "1.0.0-1"),
        ("wren", "1.0.0-rc", "1.0.0-rc.0"),
        ("wren", "1.0.0-rc.2", "1.0.0-rc.10"),
        ("wren", "1.0.0-rc", "1.0.0"),
        ("heron", "1.dev0", "1a0"), ("heron", "1a0", "1b0"),
        ("heron", "1b0", "1rc0"), ("heron", "1rc0", "1"),
        ("heron", "1", "1.post0"), ("heron", "1.post2", "1.post10"),
        ("heron", "9.post0", "1!0"),
        ("crane", "1~rc1", "1"), ("crane", "1", "1a"),
        ("crane", "1a", "1."), ("crane", "1.", "1+"),
        ("crane", "1-2", "1-10"), ("crane", "9", "1:0"),
    ]:
        call("/_test/reset", 204, None, RESET)
        release(eco, older)
        release(eco, newer)
        advisory(eco, newer, older, **INVALID)
        advisory(eco, older, newer)
        base.scan("Z", 0, [dict(ecosystem=eco, package="lib", version=older)])
        assert len(call("/exposures")["exposures"]) == 1
        base.scan("Z", 0, [dict(ecosystem=eco, package="lib", version=newer)])
        assert not call("/exposures")["exposures"]


def fleet():
    reset = copy.deepcopy(RESET)
    for deployment in reset["deployments"]:
        deployment["windows"] = list(range(7))
    call("/_test/reset", 204, None, reset)
    package_rows = []
    for eco, spelling, alternative in [
        ("crane", "01.02", "0:1.2-0"), ("heron", "1.0", "0!1.0.0"),
        ("plain", "1.0.0", "1.0.0"), ("wren", "1.0.0+build", "1.0.0+scan"),
    ]:
        assert release(eco, spelling) == {"release": dict(
            ecosystem=eco, package="lib", version=spelling, day=0)}
        release(eco, alternative, status=409, error="already_released")
        assert advisory(eco, alternative, None, eco)["advisory"]["ranges"][0]["introduced"] == alternative
        package_rows.append(dict(ecosystem=eco, package="lib", version=alternative))
    scan = base.scan("Z", 0, list(reversed(package_rows)))
    assert scan["deployment"]["packages"] == package_rows
    assert [x["ecosystem"] for x in call("/exposures")["exposures"]] == [
        "crane", "heron", "plain", "wren"]
    assert call("/exposures?ecosystem=wren")["exposures"][0]["version"] == "1.0.0+scan"
    call("/exposures?ecosystem=bad", 422, error="validation_failed")


def plans():
    reset = copy.deepcopy(RESET)
    for deployment in reset["deployments"]:
        deployment["windows"] = list(range(7))
    for eco, initial, fixed, yanked, alias in [
        ("plain", "1.0.0", "2.0.0", "1.5.0", "1.5.0"),
        ("heron", "1", "2", "1.5", "1.5.0"),
    ]:
        call("/_test/reset", 204, None, reset)
        for version in (initial, fixed, yanked):
            release(eco, version)
        advisory(eco, None, yanked)
        yank = dict(ecosystem=eco, package="lib", version=alias, day=1)
        call("/yanks", 422, "feed", yank, key=None, error="validation_failed")
        call("/yanks", 409, "feed", dict(yank, version="9.0.0"), error="unknown_release")
        response = {"yank": dict(yank, version=yanked)}
        assert call("/yanks", 200, "feed", yank, key="yank") == response
        assert call("/yanks", 200, "feed", yank, key="yank") == response
        call("/yanks", 409, "feed", yank, error="already_yanked")
        for d in ("Z", "a"):
            base.scan(d, 1, [dict(ecosystem=eco, package="lib", version=yanked)])
            base.scan(d, 1, [dict(ecosystem=eco, package="lib", version=initial)])
        freeze = {"deployment_id":"Z", "from":2, "until":3, "day":1}
        call("/freezes", 404, "other", freeze, error="not_found")
        call("/freezes", 422, "team", dict(freeze, until=1), error="validation_failed")
        call("/freezes", 422, "team", freeze, key=None, error="validation_failed")
        assert call("/freezes", 201, "team", freeze, key="freeze") == {"freeze": freeze}
        for day, slots, eligible in [(1, 2, {"Z", "a"}), (2, 2, {"a"}),
                                     (3, 2, {"a"}), (4, 1, {"Z", "a"})]:
            upgrades = call("/plans", 201, body=dict(day=day, slots=slots))["plan"]["upgrades"]
            assert upgrades and len({row["deployment_id"] for row in upgrades}) == len(upgrades)
            assert all(dict(row, deployment_id=None) == dict(
                deployment_id=None, ecosystem=eco, package="lib", version=fixed) for row in upgrades)
            assert {row["deployment_id"] for row in upgrades} <= eligible
            if slots == 2:
                assert len(upgrades) == len(eligible)
            elif eco == "plain":
                assert len(upgrades) == 1
        assert call("/freezes", 201, "team", freeze, key="freeze") == {"freeze": freeze}
        assert call("/yanks", 200, "feed", yank, key="yank") == response


def migrate():
    base.URL = legacy_url
    try:
        call("/_test/reset", 204, None, RESET)
        legacy = base.release("1.0.0", 3, key="legacy")
        base.scan("Z", 3, [dict(package="lib", version="1.0.0")])
        exported = call("/_test/export", token=None)
    finally:
        base.URL = url
    call("/_test/import", 204, None, exported)
    assert call("/summary")["day"] == 3
    assert call("/deployments/Z")["deployment"]["packages"] == [
        dict(ecosystem="plain", package="lib", version="1.0.0")]
    assert base.release("1.0.0", 3, key="legacy") == legacy
    base.release("2.0.0", 4)


if __name__ == "__main__":
    base.call = inherited
    try:
        base.contract()
        base.concurrent()
        base.volume()
    finally:
        base.call = call
    versions()
    fleet()
    plans()
    migrate()
    print("Stage 2 HTTP checks passed")
