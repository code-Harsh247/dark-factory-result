"""Unit checks of what stage 3 adds, in process: requirements on releases, `via`, plans whose
upgrades keep every requirement holding (rules 3 and 4 as stage 3 states them, checked by
brute force), reads of the past with `as_of`, and taking over a stage-2 export."""
from __future__ import annotations

import importlib.util
import itertools
import json
import pathlib
import random
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from app.core import Service  # noqa: E402
from app.store import Store  # noqa: E402
from app.versions import order  # noqa: E402
from app.rules import weight  # noqa: E402
from test_api import FLEET, Client  # noqa: E402


@pytest.fixture
def api():
    c = Client(Service())
    assert c.call("POST", "/_test/reset", body=FLEET)[0] == 204
    return c


def code(answer):
    status, payload = answer
    return status, (payload or {}).get("error", {}).get("code")


def release(api, package, version, requires=None, ecosystem="plain", day=0):
    body = {"ecosystem": ecosystem, "package": package, "version": version, "day": day}
    if requires is not None:
        body["requires"] = requires
    status, payload = api.post("/releases", "feed", body)
    assert status == 201, (body, payload)
    return payload["release"]


def needs(package, introduced=None, fixed=None):
    return {"package": package, "range": {"introduced": introduced, "fixed": fixed}}


def scan(api, deployment_id, running: dict, ecosystem="plain", day=0):
    status, payload = api.post(f"/deployments/{deployment_id}/scans", "scanner", {
        "day": day, "packages": [{"ecosystem": ecosystem, "package": p, "version": v}
                                 for p, v in running.items()]})
    assert status == 200, payload
    return payload


def advise(api, package, fixed, advisory_id="A1", ecosystem="plain", day=0, severity=50,
           introduced=None):
    status, payload = api.post("/advisories", "feed", {
        "advisory_id": advisory_id, "ecosystem": ecosystem, "package": package,
        "ranges": [{"introduced": introduced, "fixed": fixed}], "severity": severity,
        "likelihood": 10, "day": day})
    assert status == 201, payload


def plan(api, day, slots):
    status, payload = api.post("/plans", "ops", {"day": day, "slots": slots})
    assert status == 201, payload
    return payload["plan"]["upgrades"]


def moved(upgrades):
    return sorted((u["deployment_id"], u["package"], u["version"]) for u in upgrades)


# ---- an independent check of rules 3 and 4 as stage 3 states them -----------------------------

def check_plan(svc: Service, day: int, slots: int, upgrades: list) -> None:  # pylint: disable=too-many-locals
    """Rules 3 and 4 from the service's export, by brute force: every requirement on or of
    an upgraded package holds once a deployment's upgrades are carried out together, and an
    underfull plan leaves no set of upgrades of one deployment that could join it and close
    an open exposure."""
    state = json.loads(svc.export())["state"]
    deployments, advisories = state["deployments"], state["advisories"]

    def at(key, v):
        return order(key.split("/")[0], v)

    yanked = {(k, at(k, v)) for k, vs in state["yanks"].items() for v in vs}
    targets = {k: sorted(at(k, v) for v in vs if (k, at(k, v)) not in yanked)
               for k, vs in state["releases"].items()}
    wants = {}
    for key, by_version in state["requires"].items():
        eco = key.split("/")[0]
        for v, rows in by_version.items():
            wants[(key, at(key, v))] = [(f"{eco}/{r['package']}", r["range"]) for r in rows]

    def inside(key, v, ranges):
        return any((r["introduced"] is None or v >= at(key, r["introduced"])) and
                   (r["fixed"] is None or v < at(key, r["fixed"])) for r in ranges)

    def usable(deployment_id):
        d = deployments[deployment_id]
        return day % 7 in d["windows"] and not any(
            f["from"] <= day <= f["until"] for f in state["freezes"]
            if f["deployment_id"] == deployment_id)

    def holds(deployment_id, moves: dict) -> bool:
        after = {k: at(k, v) for k, v in deployments[deployment_id]["packages"].items()}
        after.update(moves)
        for key, v in after.items():
            for dep, wanted in wants.get((key, v), ()):
                if (key in moves or dep in moves) and \
                        (dep not in after or not inside(dep, after[dep], [wanted])):
                    return False
        return True

    def cost(all_moves) -> int:
        return sum(1 for (_, k, _) in all_moves if k.startswith("plain/")) + \
            len({(k, v) for (_, k, v) in all_moves if not k.startswith("plain/")})

    plan_moves, by_deployment = [], {}
    for u in upgrades:
        key = f"{u['ecosystem']}/{u['package']}"
        deployment_id = u["deployment_id"]
        assert usable(deployment_id), u
        target = at(key, u["version"])
        running = deployments[deployment_id]["packages"][key]
        assert target in targets[key] and target > at(key, running), u
        assert key not in by_deployment.get(deployment_id, {}), ("twice", u)
        by_deployment.setdefault(deployment_id, {})[key] = target
        plan_moves.append((deployment_id, key, target))
    used = cost(plan_moves)
    assert used <= slots, (used, slots)
    for deployment_id, moves in by_deployment.items():
        assert holds(deployment_id, moves), ("a requirement is left broken", deployment_id, moves)
    if used == slots:
        return
    for deployment_id, held in state["open"].items():
        if not usable(deployment_id) or not held:
            continue
        mine = by_deployment.get(deployment_id, {})
        free = [k for k in sorted(deployments[deployment_id]["packages"]) if k not in mine]
        options = [[None] + [v for v in targets.get(k, ())
                             if v > at(k, deployments[deployment_id]["packages"][k])]
                   for k in free]
        for choice in itertools.product(*options):
            extra = {k: v for k, v in zip(free, choice) if v is not None}
            if not extra:
                continue
            closes = [a for a, e in held.items()
                      if f"{e['ecosystem']}/{e['package']}" in extra and not inside(
                          f"{e['ecosystem']}/{e['package']}",
                          extra[f"{e['ecosystem']}/{e['package']}"], advisories[a]["ranges"])]
            if not closes:
                continue
            together = plan_moves + [(deployment_id, k, v) for k, v in extra.items()]
            assert not (cost(together) <= slots and holds(deployment_id, {**mine, **extra})), \
                (deployment_id, extra, closes, "left out of an underfull plan")


# ---- requirements -----------------------------------------------------------------------------

def test_a_release_shows_what_it_requires(api):
    assert release(api, "libz", "1.0.0")["requires"] == []
    got = release(api, "app", "2.1.0", [needs("libz", "1.0.0", "2.0.0")], ecosystem="wren")
    assert got == {"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 0,
                   "requires": [needs("libz", "1.0.0", "2.0.0")]}
    # versions as written, in the ecosystem's order; the package need not be released yet
    got = release(api, "app", "1.0", [needs("libz", "1.0.0.0", None), needs("other")],
                  ecosystem="heron")
    assert got["requires"] == [needs("libz", "1.0.0.0"), needs("other")]


@pytest.mark.parametrize("requires", [
    "libz", {"package": "libz"}, [needs("app")], [needs("libz"), needs("libz")],
    [needs(f"p{i}") for i in range(11)], [{"package": "libz"}],
    [{"package": "libz", "range": {"introduced": None, "fixed": None}, "ecosystem": "wren"}],
    [{"package": "Bad", "range": {"introduced": None, "fixed": None}}],
    [needs("libz", "2.0.0", "1.0.0")], [needs("libz", "1.0", None)], [needs("libz", 1, None)],
    [{"package": "libz", "range": {"introduced": None}}], [{"package": "libz", "range": []}],
    [[]], [None], None,
])
def test_a_bad_requirement_is_refused(api, requires):
    body = {"ecosystem": "wren", "package": "app", "version": "1.0.0", "day": 0,
            "requires": requires}
    assert code(api.post("/releases", "feed", body)) == (422, "validation_failed")
    del body["requires"]
    assert api.post("/releases", "feed", body)[0] == 201          # nothing was kept


LONGEST_NAME = "b" + "-9" * 31 + "z"          # 64 characters, the longest package name


@pytest.mark.parametrize("ecosystem,version,fixed", [
    ("plain", "1.0.0", "9.0.0"), ("wren", "1.0.0", "9.0.0"), ("heron", "1.0", "9.0"),
    ("crane", "1.0-1", "9.0-1")])
def test_a_requirement_names_any_valid_package_up_to_64_characters(api, ecosystem, version,
                                                                   fixed):
    assert len(LONGEST_NAME) == 64
    names = ["a", "0", "9-", "a--b", "x" * 63, "b" * 64, LONGEST_NAME]
    rows = [needs(name) for name in names]
    assert release(api, "app", version, rows, ecosystem=ecosystem)["requires"] == rows
    for i, bad in enumerate(["b" * 65, "-a", "", "A", "a_b", "a.b", " a", "é"]):
        body = {"ecosystem": ecosystem, "package": f"app{i}", "version": version, "day": 0,
                "requires": [needs(bad)]}
        assert code(api.post("/releases", "feed", body)) == (422, "validation_failed"), bad
    # the 64-character package can be released, run and reached through the requirement
    release(api, LONGEST_NAME, version, ecosystem=ecosystem)
    scan(api, "d1", {"app": version, LONGEST_NAME: version}, ecosystem=ecosystem)
    advise(api, LONGEST_NAME, fixed, ecosystem=ecosystem)
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert [(r["package"], r["via"]) for r in rows] == [(LONGEST_NAME, ["app"])]


def test_ten_requirements_are_allowed(api):
    rows = [needs(f"p{i}") for i in range(10)]
    assert release(api, "app", "1.0.0", rows)["requires"] == rows


def test_requirements_are_kept_through_export_and_restart(tmp_path):
    folder = str(tmp_path / "data")
    c = Client(Service(Store(folder, sync=False)))
    assert c.call("POST", "/_test/reset", body=FLEET)[0] == 204
    release(c, "libz", "1.0.0")
    release(c, "api", "1.0.0", [needs("libz", None, "1.1.0")])
    scan(c, "d1", {"libz": "1.0.0", "api": "1.0.0"})
    advise(c, "libz", "1.1.0")
    again = Client(Service(Store(folder, sync=False)))
    rows = again.get("/exposures", "ops")[1]["exposures"]
    assert [(r["package"], r["via"]) for r in rows] == [("libz", ["api"])]
    other = Client(Service())
    assert other.call("POST", "/_test/import", raw=again.svc.export())[0] == 204
    assert other.get("/exposures", "ops") == again.get("/exposures", "ops")
    assert other.svc.requirements("plain/api", order("plain", "1.0.0"))


# ---- via -------------------------------------------------------------------------------------

def test_via_names_the_top_level_packages_that_bring_an_exposure_in(api):
    release(api, "libz", "1.0.0", ecosystem="wren")
    release(api, "mid", "1.0.0", [needs("libz")], ecosystem="wren")
    release(api, "api", "1.0.0", [needs("mid"), needs("libz")], ecosystem="wren")
    release(api, "worker", "1.0.0", [needs("libz", "0.1.0", "2.0.0")], ecosystem="wren")
    release(api, "lone", "1.0.0", ecosystem="wren")
    scan(api, "d1", {"libz": "1.0.0", "mid": "1.0.0", "api": "1.0.0", "worker": "1.0.0",
                     "lone": "1.0.0"}, ecosystem="wren")
    for i, package in enumerate(("libz", "mid", "api", "lone")):
        advise(api, package, "9.0.0", advisory_id=f"A{i}", ecosystem="wren")
    rows = {r["package"]: r["via"] for r in api.get("/exposures", "ops")[1]["exposures"]}
    assert rows == {"libz": ["api", "worker"], "mid": ["api"], "api": ["api"], "lone": ["lone"]}


def test_via_follows_the_release_running_and_leaves_a_cycle_without_a_top(api):
    release(api, "a", "1.0.0", [needs("b")])
    release(api, "b", "1.0.0", [needs("a")])
    release(api, "b", "2.0.0")
    release(api, "c", "1.0.0", [needs("ghost")])          # requires a package not running
    scan(api, "d1", {"a": "1.0.0", "b": "1.0.0", "c": "1.0.0"})
    advise(api, "a", "9.0.0")
    advise(api, "c", "9.0.0", advisory_id="A2")
    rows = {r["package"]: r["via"] for r in api.get("/exposures", "ops")[1]["exposures"]}
    assert rows == {"a": [], "c": ["c"]}
    scan(api, "d1", {"a": "1.0.0", "b": "2.0.0", "c": "1.0.0"}, day=1)
    rows = {r["package"]: r["via"] for r in api.get("/exposures", "ops")[1]["exposures"]}
    assert rows == {"a": ["a"], "c": ["c"]}     # b 2.0.0 no longer requires a


def test_via_is_per_deployment_and_per_ecosystem(api):
    release(api, "libz", "1.0.0", ecosystem="wren")
    release(api, "libz", "1.0", ecosystem="heron")
    release(api, "api", "1.0.0", [needs("libz")], ecosystem="wren")
    for deployment_id in ("d1", "d2"):
        api.post(f"/deployments/{deployment_id}/scans", "scanner", {"day": 0, "packages": [
            {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
            {"ecosystem": "heron", "package": "libz", "version": "1.0"}] + (
            [{"ecosystem": "wren", "package": "api", "version": "1.0.0"}]
            if deployment_id == "d1" else [])})
    advise(api, "libz", "9.0.0", ecosystem="wren")
    advise(api, "libz", "9.0", advisory_id="A2", ecosystem="heron")
    rows = {(r["deployment_id"], r["ecosystem"]): r["via"]
            for r in api.get("/exposures", "ops")[1]["exposures"]}
    assert rows == {("d1", "wren"): ["api"], ("d1", "heron"): ["libz"],
                    ("d2", "wren"): ["libz"], ("d2", "heron"): ["libz"]}


# ---- plans -----------------------------------------------------------------------------------

def bundle(api, ecosystem="plain"):
    """The example of spec stage 3, "Plans"."""
    release(api, "libz", "1.0.0", ecosystem=ecosystem)
    release(api, "libz", "1.1.0", ecosystem=ecosystem)
    release(api, "libz", "2.0.0", ecosystem=ecosystem)
    for client in ("api", "worker"):
        release(api, client, "1.0.0", [needs("libz", None, "1.1.0")], ecosystem=ecosystem)
    release(api, "api", "2.0.0", [needs("libz", "1.1.0", None)], ecosystem=ecosystem)
    release(api, "worker", "2.0.0", [needs("libz", "1.1.0", "2.0.0")], ecosystem=ecosystem)
    scan(api, "d1", {"libz": "1.0.0", "api": "1.0.0", "worker": "1.0.0"}, ecosystem=ecosystem)
    advise(api, "libz", "1.1.0", ecosystem=ecosystem, severity=95)


@pytest.mark.parametrize("policy", [None, {"name": "baseline"}])
def test_the_example_of_the_spec_moves_all_three_together(policy):
    api = Client(Service(policy=policy))
    api.call("POST", "/_test/reset", body=FLEET)
    bundle(api)
    upgrades = plan(api, 0, 3)
    assert moved(upgrades) == [("d1", "api", "2.0.0"), ("d1", "libz", "1.1.0"),
                               ("d1", "worker", "2.0.0")]
    check_plan(api.svc, 0, 3, upgrades)


@pytest.mark.parametrize("policy", [None, {"name": "baseline"}])
def test_with_two_slots_the_example_may_stay_open(policy):
    api = Client(Service(policy=policy))
    api.call("POST", "/_test/reset", body=FLEET)
    bundle(api)
    upgrades = plan(api, 0, 2)
    assert ("d1", "libz") not in {(u["deployment_id"], u["package"]) for u in upgrades}
    check_plan(api.svc, 0, 2, upgrades)


@pytest.mark.parametrize("policy", [None, {"name": "baseline"}])
def test_the_example_in_wren_takes_three_shared_slots(policy):
    api = Client(Service(policy=policy))
    api.call("POST", "/_test/reset", body=FLEET)
    bundle(api, "wren")
    scan(api, "d2", {"libz": "1.0.0", "api": "1.0.0", "worker": "1.0.0"}, ecosystem="wren")
    upgrades = plan(api, 0, 3)
    assert moved(upgrades) == [(d, p, v) for d in ("d1", "d2") for p, v in
                               (("api", "2.0.0"), ("libz", "1.1.0"), ("worker", "2.0.0"))]
    check_plan(api.svc, 0, 3, upgrades)


def test_an_upgrade_must_not_break_a_requirement_on_it(api):
    release(api, "libz", "1.0.0")
    release(api, "libz", "2.0.0")
    release(api, "api", "1.0.0", [needs("libz", None, "2.0.0")])
    scan(api, "d1", {"libz": "1.0.0", "api": "1.0.0"})
    advise(api, "libz", "2.0.0")
    upgrades = plan(api, 0, 5)
    assert upgrades == []                       # no api accepts libz 2.0.0
    check_plan(api.svc, 0, 5, upgrades)
    release(api, "api", "1.1.0", [needs("libz", "2.0.0", None)], day=1)
    upgrades = plan(api, 7, 5)
    assert moved(upgrades) == [("d1", "api", "1.1.0"), ("d1", "libz", "2.0.0")]
    check_plan(api.svc, 7, 5, upgrades)


def test_an_upgrade_must_bring_what_its_new_release_requires(api):
    release(api, "libz", "1.0.0")
    release(api, "libz", "1.5.0")
    release(api, "libz", "2.0.0")
    release(api, "api", "1.0.0")
    release(api, "api", "2.0.0", [needs("libz", "1.5.0", "2.0.0")])
    scan(api, "d1", {"libz": "1.0.0", "api": "1.0.0"})
    advise(api, "api", "2.0.0")
    upgrades = plan(api, 0, 2)
    assert moved(upgrades) == [("d1", "api", "2.0.0"), ("d1", "libz", "1.5.0")]
    check_plan(api.svc, 0, 2, upgrades)
    upgrades = plan(api, 7, 1)                  # the pair needs two slots
    assert ("d1", "api") not in {(u["deployment_id"], u["package"]) for u in upgrades}
    check_plan(api.svc, 7, 1, upgrades)


def random_world(seed: int):  # pylint: disable=too-many-locals
    """A small fleet whose releases require each other, with open exposures."""
    rng = random.Random(seed)
    ecosystem = rng.choice(("plain", "wren"))
    c = Client(Service(policy={"name": "baseline"} if seed % 3 == 0 else None))
    windows = [{"deployment_id": f"d{i}", "team_id": "t1", "criticality": rng.randint(1, 5),
                "windows": sorted(rng.sample(range(7), rng.randint(1, 4)))} for i in range(4)]
    c.call("POST", "/_test/reset", body={**FLEET, "deployments": windows})
    packages = [f"p{i}" for i in range(rng.randint(2, 4))]
    versions = {p: [f"{m}.0.0" for m in range(1, rng.randint(3, 5))] for p in packages}
    for package in packages:
        for v in versions[package]:
            wanted = []
            for other in rng.sample([q for q in packages if q != package],
                                    rng.randint(0, min(2, len(packages) - 1))):
                low = rng.choice([None] + versions[other][:-1])
                highs = [h for h in versions[other] if low is None or order(ecosystem, h) >
                         order(ecosystem, low)]
                wanted.append(needs(other, low, rng.choice([None] + highs)))
            release(c, package, v, wanted, ecosystem=ecosystem)
    for deployment in windows:
        running = {p: rng.choice(versions[p][:-1]) for p in packages if rng.random() < 0.85}
        if running:
            scan(c, deployment["deployment_id"], running, ecosystem=ecosystem)
    for i, package in enumerate(packages):
        top = versions[package][-1]
        advise(c, package, rng.choice(versions[package][1:]), advisory_id=f"A{i}",
               ecosystem=ecosystem, severity=rng.randint(1, 100))
        del top
    return c, rng


@pytest.mark.parametrize("seed", range(120))
def test_random_plans_keep_rules_3_and_4_with_requirements(seed):
    c, rng = random_world(seed)
    for day in range(0, 14, rng.randint(1, 3)):
        slots = rng.randint(1, 6)
        upgrades = plan(c, day, slots)
        check_plan(c.svc, day, slots, upgrades)


# ---- reading the past ------------------------------------------------------------------------

def history(api):
    """Day 1 scan, day 2 advisory, day 3 criticality change, day 4 exploit, day 5 rescan
    inside the range, day 6 a fix."""
    for v in ("1.0.0", "1.0.5", "1.1.0"):
        release(api, "libz", v)
    release(api, "app", "1.0.0", [needs("libz")])
    scan(api, "d1", {"libz": "1.0.0"}, day=1)
    advise(api, "libz", "1.1.0", day=2, severity=95)
    assert api.post("/deployments/d1/changes", "ops", {"day": 3, "criticality": 5,
                                                       "windows": [1, 2]})[0] == 200
    assert api.post("/advisories/A1/exploited", "feed", {"day": 4})[0] == 200
    scan(api, "d1", {"libz": "1.0.5", "app": "1.0.0"}, day=5)
    scan(api, "d1", {"libz": "1.1.0", "app": "1.0.0"}, day=6)


def rows_at(api, day, extra="", token="ops"):
    status, payload = api.get(f"/exposures?as_of={day}{extra}", token)
    assert status == 200, payload
    return payload["exposures"]


def test_exposures_summary_and_a_deployment_as_they_stood(api):
    history(api)
    assert rows_at(api, 0) == rows_at(api, 1) == []
    row = {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "plain", "package": "libz",
           "version": "1.0.0", "via": ["libz"], "opened_day": 2, "fix_by": 9,
           "exploited": False, "overdue": False, "accepted_until": None}
    assert rows_at(api, 2) == rows_at(api, 3) == [row]
    assert rows_at(api, 4) == [{**row, "exploited": True}]
    assert rows_at(api, 5) == [{**row, "version": "1.0.5", "via": ["app"], "exploited": True}]
    assert rows_at(api, 6) == []
    assert api.get("/summary?as_of=2", "ops")[1] == {
        "day": 2, "open_exposures": 1, "overdue": 0, "exploited_open": 0,
        "risk": weight(3, 95, None, 2, 9)}
    assert api.get("/summary?as_of=3", "ops")[1]["risk"] == weight(5, 95, None, 3, 9)
    assert api.get("/summary?as_of=4", "ops")[1] == {
        "day": 4, "open_exposures": 1, "overdue": 0, "exploited_open": 1,
        "risk": weight(5, 95, 4, 4, 9)}
    assert api.get("/summary?as_of=6", "ops")[1] == {
        "day": 6, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}
    deployment = {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0],
                  "packages": [], "last_scan_day": None}
    assert api.get("/deployments/d1?as_of=0", "ops")[1]["deployment"] == deployment
    assert api.get("/deployments/d1?as_of=2", "ops")[1]["deployment"] == {
        **deployment, "packages": [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}],
        "last_scan_day": 1}
    assert api.get("/deployments/d1?as_of=3", "tok-t1")[1]["deployment"]["criticality"] == 5
    assert api.get("/deployments/d1?as_of=6", "ops")[1]["deployment"] == \
        api.get("/deployments/d1", "ops")[1]["deployment"]


def test_overdue_as_of_a_later_day(api):
    for v in ("1.0.0", "2.0.0"):
        release(api, "libz", v)
    scan(api, "d1", {"libz": "1.0.0"})
    advise(api, "libz", "2.0.0", severity=95)                    # fix by day 7
    release(api, "other", "1.0.0", day=20)
    assert [r["overdue"] for r in rows_at(api, 7)] == [False]
    assert [r["overdue"] for r in rows_at(api, 8)] == [True]
    assert api.get("/summary?as_of=8", "ops")[1]["overdue"] == 1
    assert api.get("/summary?as_of=8", "ops")[1]["risk"] == weight(3, 95, None, 8, 7)


def test_other_parameters_still_apply_as_of_a_day(api):
    history(api)
    release(api, "libz", "1.0", ecosystem="heron", day=6)
    scan(api, "d2", {"libz": "1.0"}, ecosystem="heron", day=6)
    advise(api, "libz", "2.0", advisory_id="H1", ecosystem="heron", day=6)
    scan(api, "d2", {"libz": "1.0"}, ecosystem="heron", day=7)
    assert [r["advisory_id"] for r in rows_at(api, 5)] == ["A1"]
    assert [r["advisory_id"] for r in rows_at(api, 6, "&ecosystem=heron")] == ["H1"]
    assert rows_at(api, 5, "&ecosystem=heron") == []
    assert rows_at(api, 4, "&deployment_id=d2") == []
    assert [r["advisory_id"] for r in rows_at(api, 5, "", "tok-t1")] == ["A1"]
    assert rows_at(api, 5, "", "tok-t2") == []
    status, payload = api.get("/exposures?as_of=5&limit=1", "ops")
    assert len(payload["exposures"]) == 1 and payload["has_more"] is False
    assert rows_at(api, 5, "&after=d1/A1") == []
    assert code(api.get("/exposures?as_of=5&deployment_id=d2", "tok-t1")) == (404, "not_found")
    assert code(api.get("/deployments/d2?as_of=1", "tok-t1")) == (404, "not_found")
    del status


@pytest.mark.parametrize("value", ["-1", "8", "x", "1.5", "", "%201", "1e0", "+1", "٣"])
def test_as_of_outside_the_days_seen_is_refused(api, value):
    history(api)
    api.post("/releases", "feed", {"package": "zz", "version": "1.0.0", "day": 7})
    for path in ("/exposures", "/summary", "/deployments/d1"):
        assert code(api.get(f"{path}?as_of={value}", "ops")) == (422, "validation_failed"), path
    assert api.get("/exposures?as_of=7", "ops")[0] == 200
    assert api.get("/exposures?as_of=0007", "ops")[0] == 200


def test_as_of_is_checked_after_limit_and_after(api):
    history(api)
    status, payload = api.get("/exposures?limit=0&as_of=99", "ops")
    assert status == 422 and "limit" in payload["error"]["message"]
    status, payload = api.get("/exposures?after=bad&as_of=99", "ops")
    assert status == 422 and "after" in payload["error"]["message"]
    status, payload = api.get("/exposures?as_of=99", "ops")
    assert status == 422 and "as_of" in payload["error"]["message"]


def test_the_past_survives_a_restart_and_an_export(tmp_path):
    folder = str(tmp_path / "data")
    c = Client(Service(Store(folder, sync=False)))
    c.call("POST", "/_test/reset", body=FLEET)
    history(c)
    seen = {day: (rows_at(c, day), c.get(f"/summary?as_of={day}", "ops"),
                  c.get(f"/deployments/d1?as_of={day}", "ops")) for day in range(7)}
    again = Client(Service(Store(folder, sync=False)))
    other = Client(Service())
    assert other.call("POST", "/_test/import", raw=again.svc.export())[0] == 204
    for client in (again, other):
        for day in range(7):
            assert (rows_at(client, day), client.get(f"/summary?as_of={day}", "ops"),
                    client.get(f"/deployments/d1?as_of={day}", "ops")) == seen[day], day


def test_the_past_matches_a_replay_of_random_requests():  # pylint: disable=too-many-locals
    """Every day's reads as of that day equal the reads made at the end of that day."""
    rng = random.Random(7)
    c = Client(Service())
    c.call("POST", "/_test/reset", body=FLEET)
    versions = [f"1.{m}.0" for m in range(6)]
    for package in ("a", "b", "c"):
        for v in versions[:3]:
            release(c, package, v, [needs("a")] if package != "a" and rng.random() < 0.5 else [])
    seen = {}
    advisories = 0
    for day in range(25):
        for _ in range(rng.randint(0, 4)):
            roll = rng.random()
            if roll < 0.45:
                d = rng.choice(["d1", "d2", "d3"])
                scan(c, d, {p: rng.choice(versions[:3]) for p in ("a", "b", "c")
                            if rng.random() < 0.8}, day=day)
            elif roll < 0.65:
                advisories += 1
                advise(c, rng.choice("abc"), rng.choice(versions[1:3]),
                       advisory_id=f"A{advisories}", day=day, severity=rng.randint(1, 100))
            elif roll < 0.8 and advisories:
                c.post(f"/advisories/A{rng.randint(1, advisories)}/exploited", "feed",
                       {"day": day})
            else:
                c.post(f"/deployments/{rng.choice(['d1', 'd2', 'd3'])}/changes", "ops",
                       {"day": day, "criticality": rng.randint(1, 5)})
        c.post("/releases", "feed", {"package": "tick", "version": f"{day}.0.0", "day": day})
        seen[day] = (c.get("/exposures?limit=500", "ops")[1]["exposures"],
                     c.get("/summary", "ops")[1],
                     [c.get(f"/deployments/{d}", "ops")[1] for d in ("d1", "d2", "d3")])
    for day, (rows, summary, records) in seen.items():
        assert rows_at(c, day, "&limit=500") == rows, day
        assert c.get(f"/summary?as_of={day}", "ops")[1] == summary, day
        assert [c.get(f"/deployments/{d}?as_of={day}", "ops")[1] for d in ("d1", "d2", "d3")] \
            == records, day


# ---- taking over a stage-2 export ------------------------------------------------------------

def stage_2_service():
    """The accepted stage-2 service, loaded from `../stage-2` under its own name."""
    folder = HERE.parent / "stage-2" / "app"
    name = "stage2app"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, folder / "__init__.py", submodule_search_locations=[str(folder)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return importlib.import_module(f"{name}.core").Service()


def test_a_stage_2_export_continues_here():  # pylint: disable=too-many-locals
    old = Client(stage_2_service())
    assert old.call("POST", "/_test/reset", body=FLEET)[0] == 204
    for v in ("1.0", "1.1", "2.0"):
        assert old.post("/releases", "feed", {"ecosystem": "heron", "package": "libz",
                                              "version": v, "day": 0})[0] == 201
    assert old.post("/releases", "feed", {"package": "libz", "version": "1.0.0",
                                          "day": 0})[0] == 201
    refused = old.post("/deployments/d1/scans", "scanner", {"day": 1, "packages": [
        {"ecosystem": "heron", "package": "libz", "version": "9.0"}]}, key="refused")
    assert refused[0] == 409
    body = {"day": 2, "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.0"},
                                   {"package": "libz", "version": "1.0.0"}]}
    first = old.post("/deployments/d1/scans", "scanner", body, key="scan")
    assert old.post("/advisories", "feed", {
        "advisory_id": "A1", "ecosystem": "heron", "package": "libz",
        "ranges": [{"introduced": None, "fixed": "1.1"}], "severity": 80, "likelihood": 10,
        "day": 3})[0] == 201
    assert old.post("/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                       "version": "1.1", "day": 4})[0] == 200
    document = old.svc.export()
    assert json.loads(document)["version"] == 2
    new = Client(Service())
    assert new.call("POST", "/_test/import", raw=document)[0] == 204
    rows = new.get("/exposures", "ops")[1]["exposures"]
    old_rows = old.get("/exposures", "ops")[1]["exposures"]
    assert rows == [{**r, "via": ["libz"], "accepted_until": None} for r in old_rows]
    assert new.get("/summary", "ops") == old.get("/summary", "ops")
    assert new.post("/deployments/d1/scans", "scanner", body, key="scan") == first
    assert new.post("/deployments/d1/scans", "scanner", refused_body(), key="refused") == refused
    # nothing before the document's last day can be read back; that day and later can
    assert code(new.get("/exposures?as_of=3", "ops")) == (422, "validation_failed")
    assert code(new.get("/summary?as_of=0", "ops")) == (422, "validation_failed")
    assert code(new.get("/deployments/d1?as_of=3", "ops")) == (422, "validation_failed")
    assert rows_at(new, 4) == rows
    assert new.get("/deployments/d1?as_of=4", "ops") == new.get("/deployments/d1", "ops")
    # the quarter continues: no yanked release, and releases now may require
    upgrades = plan(new, 7, 2)
    assert moved(upgrades) == [("d1", "libz", "2.0")]
    release(new, "app", "1.0", [needs("libz", "2.0")], ecosystem="heron", day=7)
    assert rows_at(new, 7) == new.get("/exposures", "ops")[1]["exposures"] == rows
    assert code(new.post("/releases", "feed", {"package": "x", "version": "1.0.0",
                                               "day": 6})) == (409, "stale_time")
    # a stage-3 export goes round again with its past
    again = Client(Service())
    assert again.call("POST", "/_test/import", raw=new.svc.export())[0] == 204
    assert rows_at(again, 4) == rows
    assert code(again.get("/exposures?as_of=3", "ops")) == (422, "validation_failed")


def refused_body():
    return {"day": 1, "packages": [{"ecosystem": "heron", "package": "libz", "version": "9.0"}]}


def test_a_stage_1_export_reads_back_from_its_last_day():
    folder = HERE.parent / "stage-1" / "app"
    name = "stage1app"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, folder / "__init__.py", submodule_search_locations=[str(folder)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    old = Client(importlib.import_module(f"{name}.core").Service())
    old.call("POST", "/_test/reset", body=FLEET)
    old.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0})
    old.post("/deployments/d1/scans", "scanner", {"day": 2, "packages": [
        {"package": "libz", "version": "1.0.0"}]})
    old.post("/advisories", "feed", {"advisory_id": "A1", "package": "libz", "ranges": [
        {"introduced": None, "fixed": "2.0.0"}], "severity": 50, "likelihood": 10, "day": 5})
    new = Client(Service())
    assert new.call("POST", "/_test/import", raw=old.svc.export())[0] == 204
    assert code(new.get("/exposures?as_of=4", "ops")) == (422, "validation_failed")
    assert [r["via"] for r in rows_at(new, 5)] == [["libz"]]
