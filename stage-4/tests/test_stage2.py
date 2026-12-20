"""Unit checks of what stage 2 adds, in process: ecosystems, the four version orders, shared
slots, yanks, freezes, taking over a stage-1 export, and the dashboard page."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import random
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from app.core import Service  # noqa: E402
from app.versions import order  # noqa: E402
from test_api import FLEET, Client, check_plan  # noqa: E402


@pytest.fixture
def api():
    c = Client(Service())
    assert c.call("POST", "/_test/reset", body=FLEET)[0] == 204
    return c


def code(answer):
    status, payload = answer
    return status, (payload or {}).get("error", {}).get("code")


def release(api, ecosystem, package, *versions, day=0):
    for v in versions:
        body = {"package": package, "version": v, "day": day}
        if ecosystem is not None:
            body["ecosystem"] = ecosystem
        assert api.post("/releases", "feed", body)[0] == 201, (ecosystem, v)


def advise(api, ecosystem, package, ranges, advisory_id="A1", day=0, severity=50):
    return api.post("/advisories", "feed", {
        "advisory_id": advisory_id, "ecosystem": ecosystem, "package": package,
        "ranges": ranges, "severity": severity, "likelihood": 10, "day": day})


def scan(api, deployment_id, *running, day=0):
    return api.post(f"/deployments/{deployment_id}/scans", "scanner", {"day": day, "packages": [
        {"ecosystem": e, "package": p, "version": v} for e, p, v in running]})


def plan(api, day, slots):
    status, payload = api.post("/plans", "ops", {"day": day, "slots": slots})
    assert status == 201, payload
    return payload["plan"]["upgrades"]


# ---- versions -------------------------------------------------------------------------------

ORDERED = {   # each list oldest first; spec stage 2 "Versions" and its examples
    "plain": ["0.0.0", "1.9.0", "1.10.0", "2.0.0", "999999999.0.0"],
    # a numeric identifier is newer than an alphanumeric one (spec stage 2, wren rule 3)
    "wren": ["1.0.0-alpha", "1.0.0-alpha.beta", "1.0.0-alpha.1", "1.0.0-beta", "1.0.0-beta.2",
             "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.4.0-rc.2", "1.4.0", "2.0.0-rc.1", "2.0.0"],
    "heron": ["1.0.dev0", "1.0a1", "1.0a2", "1.0b1", "1.0rc1", "1.0", "1.0.post1", "1.0.post2",
              "1.1", "1.4.2", "2.0rc1", "2.0", "2.0.post3", "3.1.dev0", "9.0", "1!0.1", "1!0.3"],
    "crane": ["0.9~rc1", "0.9", "0.9-1", "1.0~rc1-1", "1.0-1", "1.0-2", "1.0A", "1.0Z", "1.0a",
              "1.0aA", "1.0b", "1.0.1",
              "1.0+dfsg", "1.2", "1.2-3", "1.10+dfsg.1", "1:0.1", "2:0.9~rc1-1"],
}
SAME = [("heron", "2.0", "2.0.0"), ("heron", "2", "0!2.0.0.0"), ("heron", "1.0", "1.0.0.0.0"),
        ("wren", "1.4.0", "1.4.0+exp.7"), ("wren", "1.4.0-rc.2", "1.4.0-rc.2+exp.7"),
        ("crane", "1.0", "0:1.0"), ("crane", "1.0", "1.0-0"), ("crane", "1.01", "1.1"),
        ("crane", "1.0-1", "0:1.0-01")]
NOT_VERSIONS = {
    "plain": ["1.0", "01.0.0", "1.0.0-rc.1", "1.0.0 ", "1234567890.0.0", "a.b.c", ""],
    "wren": ["1.0", "1.0.0-", "1.0.0-01", "1.0.0-rc..1", "1.0.0+", "1.0.0+a_b", "01.0.0",
             "1.0.0-rc.1234567890"],
    "heron": ["1.0.0.0.0.0", "1.0c1", "1.0-post1", "1.0.post", "1.0a1.post1", "01.0", "1!",
              "!1.0", "1.0rc", "v1.0", "1.0.dev01"],
    "crane": ["a1.0", "1.0-", "1:", "1.0_1", "1.0-1-2", "01:1.0", "1.1234567890", "1.0-a/b",
              ":1.0", "1.0~rc1-1234567890"],
}


@pytest.mark.parametrize("ecosystem", sorted(ORDERED))
def test_each_ecosystem_orders_its_versions(ecosystem):
    keys = [order(ecosystem, v) for v in ORDERED[ecosystem]]
    assert None not in keys
    assert all(a < b for a, b in zip(keys, keys[1:])), ecosystem


@pytest.mark.parametrize("ecosystem, a, b", SAME)
def test_one_version_written_two_ways_is_the_same(ecosystem, a, b):
    assert order(ecosystem, a) is not None and order(ecosystem, a) == order(ecosystem, b)


@pytest.mark.parametrize("ecosystem", sorted(NOT_VERSIONS))
def test_text_that_is_no_version_is_refused(ecosystem):
    for text in NOT_VERSIONS[ecosystem] + ["1" * 65, "1.0.0" + "\u0661", None, 1]:
        assert order(ecosystem, text) is None, (ecosystem, text)


def test_sixty_four_characters_is_the_longest_version():
    longest = "1.0~" + "a" * 60
    assert len(longest) == 64 and order("crane", longest) is not None
    assert order("crane", longest + "a") is None


# ---- ecosystems -----------------------------------------------------------------------------

def test_ecosystem_is_optional_plain_and_checked(api):
    assert api.post("/releases", "feed", {"package": "libz", "version": "1.0.0", "day": 0}) == (
        201, {"release": {"ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 0,
                          "requires": []}})
    for bad in ("pip", "", None, "Plain", 3):
        assert code(api.post("/releases", "feed", {"ecosystem": bad, "package": "libz",
                                                   "version": "1.0.0", "day": 0})) == \
            (422, "validation_failed"), bad
    assert code(api.post("/releases", "feed", {"ecosystem": "heron", "package": "libz",
                                               "version": "1.0.0-1", "day": 0})) == \
        (422, "validation_failed")
    assert code(advise(api, "pip", "libz", [{"introduced": None, "fixed": "1.0.0"}])) == \
        (422, "validation_failed")
    assert code(advise(api, "heron", "libz", [{"introduced": None, "fixed": "1.0~rc1"}])) == \
        (422, "validation_failed")
    assert code(advise(api, "heron", "libz", [{"introduced": "2.0", "fixed": "2.0.0"}])) == \
        (422, "validation_failed")         # introduced must be older than fixed
    assert code(scan(api, "d1", ("pip", "libz", "1.0.0"))) == (422, "validation_failed")


def test_a_package_is_its_ecosystem_and_its_name(api):
    release(api, "wren", "libz", "1.0.0", "1.1.0")
    release(api, None, "libz", "1.0.0")
    release(api, "crane", "aaa", "1.0-1")
    assert advise(api, "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}])[1][
        "advisory"]["ecosystem"] == "wren"
    assert code(scan(api, "d1", ("heron", "libz", "1.0"))) == (409, "unknown_release")
    assert code(scan(api, "d1", ("wren", "libz", "1.0.0"), ("wren", "libz", "1.1.0"))) == \
        (422, "validation_failed")
    got = scan(api, "d1", ("wren", "libz", "1.0.0+build.3"), ("plain", "libz", "1.0.0"),
               ("crane", "aaa", "0:1.0-1"))
    assert got[0] == 200
    assert got[1]["deployment"]["packages"] == [
        {"ecosystem": "crane", "package": "aaa", "version": "0:1.0-1"},
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0+build.3"}]
    rows = api.get("/exposures", "ops")[1]["exposures"]
    assert [(r["ecosystem"], r["package"], r["version"]) for r in rows] == [
        ("wren", "libz", "1.0.0+build.3")]
    assert api.get("/exposures?ecosystem=wren", "ops")[1]["exposures"] == rows
    assert api.get("/exposures?ecosystem=plain", "ops")[1]["exposures"] == []
    for bad in ("pip", "", "WREN"):
        assert code(api.get(f"/exposures?ecosystem={bad}", "ops")) == (422, "validation_failed")
    upgrades = plan(api, 0, 1)
    assert upgrades == [{"deployment_id": "d1", "ecosystem": "wren", "package": "libz",
                         "version": "1.1.0"}]


def test_a_release_is_known_by_its_version_not_its_text(api):
    release(api, "heron", "libz", "2.0")
    assert code(api.post("/releases", "feed", {"ecosystem": "heron", "package": "libz",
                                               "version": "2.0.0", "day": 0})) == \
        (409, "already_released")
    release(api, "crane", "libz", "2.0")          # another package
    got = scan(api, "d1", ("heron", "libz", "0!2.0.0"))
    assert got[0] == 200 and got[1]["deployment"]["packages"][0]["version"] == "0!2.0.0"


@pytest.mark.parametrize("ecosystem, older, newer", [
    ("plain", "1.9.0", "1.10.0"), ("wren", "2.0.0-rc.1", "2.0.0"),
    ("heron", "9.0", "1!0.1"), ("crane", "1.0~rc1-1", "1.0-1")])
def test_ranges_compare_in_their_ecosystem(api, ecosystem, older, newer):
    release(api, ecosystem, "libz", older, newer)
    assert advise(api, ecosystem, "libz", [{"introduced": None, "fixed": newer}])[0] == 201
    scan(api, "d1", (ecosystem, "libz", older))
    scan(api, "d3", (ecosystem, "libz", newer))
    assert [r["deployment_id"] for r in api.get("/exposures", "ops")[1]["exposures"]] == ["d1"]


# ---- plans: shared slots --------------------------------------------------------------------

def test_upgrades_to_one_version_share_a_slot(api):
    release(api, "crane", "libq", "1.0-1", "1.0-2")
    release(api, None, "libp", "1.0.0", "1.1.0")
    advise(api, "crane", "libq", [{"introduced": None, "fixed": "1.0-2"}])
    advise(api, "plain", "libp", [{"introduced": None, "fixed": "1.1.0"}], advisory_id="A2")
    for d in ("d1", "d2", "d3"):
        scan(api, d, ("crane", "libq", "1.0-1"), ("plain", "libp", "1.0.0"))
    upgrades = plan(api, 0, 2)
    crane = sorted(u["deployment_id"] for u in upgrades if u["ecosystem"] == "crane")
    assert crane == ["d1", "d2", "d3"]
    assert sum(u["ecosystem"] == "plain" for u in upgrades) == 1
    check_plan(api.svc, 0, 2, upgrades)


def test_one_spare_slot_keeps_rule_4(api):
    """Rule 4 counts slots: three upgrades in one group take one slot of two, so the second
    slot must still go to a closable upgrade."""
    release(api, "heron", "libz", "2.0", "2.1")
    release(api, "heron", "libq", "1.0", "1.1")
    advise(api, "heron", "libz", [{"introduced": None, "fixed": "2.1"}])
    advise(api, "heron", "libq", [{"introduced": None, "fixed": "1.1"}], advisory_id="A2",
           severity=1)
    for d in ("d1", "d2", "d3"):
        scan(api, d, ("heron", "libz", "2.0.0"))
    scan(api, "d3", ("heron", "libz", "2.0"), ("heron", "libq", "1.0"))
    upgrades = plan(api, 0, 2)
    check_plan(api.svc, 0, 2, upgrades)
    assert ("d3", "libq") in {(u["deployment_id"], u["package"]) for u in upgrades}


def ecosystem_fleet(seed: int) -> Client:
    """A random fleet across the four ecosystems with versions written several ways, random
    advisories, yanks and freezes."""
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
    spell = {
        "plain": (lambda a, b: f"1.{a}.{b}", lambda v: v),
        "wren": (lambda a, b: f"1.{a}.{b}", lambda v: f"{v}+b{rng.randint(1, 9)}"),
        "heron": (lambda a, b: f"1.{a}.{b}" if b else f"1.{a}", lambda v: f"0!{v}.0"),
        "crane": (lambda a, b: f"1.{a}-{b + 1}", lambda v: f"0:{v}"),
    }
    packages = [(rng.choice(sorted(spell)), f"p{i}") for i in range(rng.randint(1, 6))]
    versions = {}
    for ecosystem, name in packages:
        made, _ = spell[ecosystem]
        versions[(ecosystem, name)] = sorted({made(rng.randint(0, 3), rng.randint(0, 5))
                                              for _ in range(6)},
                                             key=lambda v, e=ecosystem: order(e, v))
        release(c, ecosystem, name, *versions[(ecosystem, name)])
    for d in deployments:
        chosen = rng.sample(packages, rng.randint(0, len(packages)))
        running = []
        for ecosystem, name in chosen:
            v = rng.choice(versions[(ecosystem, name)])
            running.append((ecosystem, name, spell[ecosystem][1](v) if rng.random() < 0.3 else v))
        assert scan(c, d["deployment_id"], *running)[0] == 200
    for i in range(rng.randint(1, 12)):
        ecosystem, name = rng.choice(packages)
        vs = versions[(ecosystem, name)]
        lo, hi = sorted(rng.sample(vs, 2), key=lambda v, e=ecosystem: order(e, v)) \
            if len(vs) > 1 else (None, None)
        ranges = [{"introduced": None if lo is None or rng.random() < 0.2 else lo,
                   "fixed": None if hi is None or rng.random() < 0.1 else hi}]
        assert advise(c, ecosystem, name, ranges, advisory_id=f"A{i}",
                      severity=rng.randint(0, 100))[0] == 201
    for _ in range(rng.randint(0, 4)):
        ecosystem, name = rng.choice(packages)
        c.post("/yanks", "feed", {"ecosystem": ecosystem, "package": name,
                                  "version": rng.choice(versions[(ecosystem, name)]), "day": 0})
    for _ in range(rng.randint(0, 6)):
        start = rng.randint(0, 5)
        assert c.post("/freezes", "ops", {"deployment_id": rng.choice(deployments)["deployment_id"],
                                          "from": start, "until": start + rng.randint(0, 3),
                                          "day": 0})[0] == 201
    return c


@pytest.mark.parametrize("seed", range(30))
@pytest.mark.parametrize("policy", [None, {"name": "baseline"}])
def test_random_plans_in_four_ecosystems_keep_rules_3_and_4(seed, policy):
    c = ecosystem_fleet(seed)
    c.svc.policy = policy
    rng = random.Random(1000 + seed)
    for day in range(7):
        slots = rng.choice((0, 1, 2, 3, 5, 40))
        check_plan(c.svc, day, slots, plan(c, day, slots))


# ---- yanks ----------------------------------------------------------------------------------

def test_a_yank_names_the_release_as_released(api):
    release(api, "heron", "libz", "2.0")
    assert api.post("/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                       "version": "2.0.0", "day": 9}) == \
        (200, {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}})
    assert code(api.post("/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                            "version": "0!2", "day": 9})) == \
        (409, "already_yanked")
    assert code(api.post("/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                            "version": "2.1", "day": 9})) == \
        (409, "unknown_release")
    assert code(api.post("/yanks", "feed", {"package": "libz", "version": "2.0.0",
                                            "day": 9})) == (409, "unknown_release")
    assert code(api.post("/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                            "version": "2.0", "day": 8})) == (409, "stale_time")
    assert code(api.post("/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                            "version": "x", "day": 9})) == \
        (422, "validation_failed")
    assert code(api.post("/yanks", "ops", {"ecosystem": "heron", "package": "libz",
                                           "version": "2.0", "day": 9})) == (403, "forbidden")
    assert code(api.post("/yanks", "feed", {"ecosystem": "heron", "package": "libz",
                                            "version": "2.0", "day": 9}, key=None)) == \
        (422, "validation_failed")


def test_a_yank_repeats_under_its_key(api):
    release(api, "wren", "libz", "1.0.0")
    body = {"ecosystem": "wren", "package": "libz", "version": "1.0.0+x", "day": 1}
    first = api.post("/yanks", "feed", body, key="y1")
    assert first == (200, {"yank": {"ecosystem": "wren", "package": "libz", "version": "1.0.0",
                                    "day": 1}})
    assert api.post("/yanks", "feed", body, key="y1") == first
    assert code(api.post("/yanks", "feed", {**body, "day": 2}, key="y1")) == \
        (409, "idempotency_key_reuse")


def test_a_yanked_release_is_never_planned_but_may_be_scanned(api):
    release(api, "wren", "libz", "1.0.0", "1.1.0", "1.2.0")
    advise(api, "wren", "libz", [{"introduced": None, "fixed": "1.1.0"}])
    scan(api, "d3", ("wren", "libz", "1.0.0"))
    assert api.post("/yanks", "feed", {"ecosystem": "wren", "package": "libz",
                                       "version": "1.1.0", "day": 0})[0] == 200
    for policy in (None, {"name": "baseline"}):
        api.svc.policy = policy
        api.svc.state["plans"].clear()
        upgrades = plan(api, 0, 2)
        assert [(u["deployment_id"], u["version"]) for u in upgrades] == [("d3", "1.2.0")]
    assert scan(api, "d3", ("wren", "libz", "1.1.0+b2"))[0] == 200


def test_with_every_closer_yanked_nothing_is_owed(api):
    release(api, "crane", "libz", "1.0-1", "1.0-2")
    advise(api, "crane", "libz", [{"introduced": None, "fixed": "1.0-2"}])
    scan(api, "d3", ("crane", "libz", "1.0-1"))
    api.post("/yanks", "feed", {"ecosystem": "crane", "package": "libz", "version": "0:1.0-2",
                                "day": 0})
    assert plan(api, 0, 3) == []


# ---- freezes --------------------------------------------------------------------------------

def test_a_freeze_answers_what_it_freezes(api):
    body = {"deployment_id": "d1", "from": 1, "until": 3, "day": 0}
    assert api.post("/freezes", "tok-t1", body) == (201, {"freeze": body})
    assert api.post("/freezes", "ops", {**body, "deployment_id": "d2"})[0] == 201
    assert api.post("/freezes", "ops", {**body, "from": 0, "until": 0})[0] == 201
    assert code(api.post("/freezes", "tok-t1", {**body, "deployment_id": "d2"})) == \
        (404, "not_found")                  # another team's
    assert code(api.post("/freezes", "ops", {**body, "deployment_id": "d9"})) == \
        (404, "not_found")
    assert code(api.post("/freezes", "feed", body)) == (403, "forbidden")
    assert code(api.post("/freezes", "scanner", body)) == (403, "forbidden")
    for bad in ({"from": -1}, {"from": 2, "until": 1}, {"from": "1"}, {"until": None},
                {"extra": 1}, {"deployment_id": "bad id"}, {"day": -1}):
        assert code(api.post("/freezes", "ops", {**body, "day": 1, "from": 1, **bad})) == \
            (422, "validation_failed"), bad
    assert code(api.post("/freezes", "ops", {**body, "day": 1, "from": 0})) == \
        (422, "validation_failed")          # from before day
    api.post("/releases", "feed", {"package": "x", "version": "1.0.0", "day": 5})
    assert code(api.post("/freezes", "ops", {**body, "from": 6, "until": 6, "day": 4})) == \
        (409, "stale_time")


def test_a_freeze_repeats_under_its_key(api):
    body = {"deployment_id": "d1", "from": 1, "until": 3, "day": 0}
    first = api.post("/freezes", "ops", body, key="f1")
    assert api.post("/freezes", "ops", body, key="f1") == first
    assert code(api.post("/freezes", "ops", {**body, "until": 4}, key="f1")) == \
        (409, "idempotency_key_reuse")
    missing = {**body, "deployment_id": "d9"}
    assert api.post("/freezes", "ops", missing, key="f2") == \
        api.post("/freezes", "ops", missing, key="f2")
    assert len(api.svc.state["freezes"]) == 1


def test_a_frozen_deployment_gets_no_upgrade(api):
    release(api, "heron", "libz", "1.0", "1.1")
    advise(api, "heron", "libz", [{"introduced": None, "fixed": "1.1"}], severity=95)
    scan(api, "d3", ("heron", "libz", "1.0"))
    api.post("/freezes", "tok-t1", {"deployment_id": "d3", "from": 1, "until": 2, "day": 0})
    for day, want in ((1, []), (2, []), (3, ["d3"])):
        for policy in (None, {"name": "baseline"}):
            api.svc.policy = policy
            api.svc.state["plans"].pop(str(day), None)
            assert [u["deployment_id"] for u in plan(api, day, 5)] == want, (day, policy)


# ---- taking over a stage-1 service ----------------------------------------------------------

def stage_1_service():
    """The stage-1 service of this repository, loaded under another name, or None."""
    folder = HERE.parent / "stage-1" / "app"
    if not (folder / "core.py").is_file():
        return None
    name = "stage1app"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, folder / "__init__.py", submodule_search_locations=[str(folder)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return importlib.import_module(f"{name}.core").Service()


def test_a_stage_1_export_continues_here():
    old = stage_1_service()
    if old is None:
        pytest.skip("no stage-1 folder beside this one")
    before = Client(old)
    assert before.call("POST", "/_test/reset", body=FLEET)[0] == 204
    for v in ("1.0.0", "1.1.0", "1.2.0"):
        before.post("/releases", "feed", {"package": "libz", "version": v, "day": 0})
    advisory = {"advisory_id": "A1", "package": "libz",
                "ranges": [{"introduced": "1.0.0", "fixed": "1.1.0"}], "severity": 75,
                "likelihood": 100, "day": 1}
    first = before.post("/advisories", "feed", advisory, key="adv-1")
    refused_scan = {"day": 1, "packages": [{"package": "libq", "version": "1.0.0"}]}
    refused = before.post("/deployments/d2/scans", "scanner", refused_scan, key="scan-refused")
    assert code(refused) == (409, "unknown_release")
    before.post("/releases", "feed", {"package": "libq", "version": "1.0.0", "day": 1})
    for d in ("d1", "d3"):
        before.post(f"/deployments/{d}/scans", "scanner",
                    {"day": 2, "packages": [{"package": "libz", "version": "1.0.0"}]})
    before.post("/deployments/d3/scans", "scanner",           # d3's exposure closes
                {"day": 2, "packages": [{"package": "libz", "version": "1.1.0"}]})
    planned = before.post("/plans", "ops", {"day": 2, "slots": 0}, key="plan-2")
    document = json.loads(old.export())
    closed_before = document["state"]["closed"]
    assert [(c["deployment_id"], c["advisory_id"]) for c in closed_before] == [("d3", "A1")]

    after = Client(Service())
    status, _ = after.call("POST", "/_test/import", raw=json.dumps(document).encode())
    assert status == 204
    # responses completed before the export repeat exactly, as stage 1 wrote them
    assert after.post("/advisories", "feed", advisory, key="adv-1") == first
    assert after.post("/plans", "ops", {"day": 2, "slots": 0}, key="plan-2") == planned
    assert "ecosystem" not in first[1]["advisory"]
    # a refusal is a completed response too: it repeats, though the scan would succeed now
    assert after.post("/deployments/d2/scans", "scanner", refused_scan,
                      key="scan-refused") == refused
    # what stage 1 recorded as closed stays recorded, in plain
    closed_after = json.loads(after.svc.export())["state"]["closed"]
    assert closed_after == [{"ecosystem": "plain", **c} for c in closed_before]
    # and the quarter goes on, every package in plain
    rows = after.get("/exposures", "ops")[1]["exposures"]
    assert [(r["ecosystem"], r["package"], r["version"]) for r in rows] == \
        [("plain", "libz", "1.0.0")]
    assert after.get("/deployments/d1", "ops")[1]["deployment"]["packages"] == [
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]
    assert code(after.post("/releases", "feed", {"package": "libz", "version": "1.0.0",
                                                 "day": 2})) == (409, "already_released")
    assert code(after.post("/plans", "ops", {"day": 2, "slots": 1})) == (409, "already_planned")
    upgrades = after.post("/plans", "ops", {"day": 7, "slots": 1})[1]["plan"]["upgrades"]
    assert [(u["deployment_id"], u["ecosystem"], u["package"]) for u in upgrades] == \
        [("d1", "plain", "libz")] and upgrades[0]["version"] in ("1.1.0", "1.2.0")
    assert code(after.post("/releases", "feed", {"package": "libz", "version": "1.3.0",
                                                 "day": 6})) == (409, "stale_time")
    # its own export goes round again
    again = Client(Service())
    assert again.call("POST", "/_test/import", raw=after.svc.export())[0] == 204
    assert again.get("/summary", "ops") == after.get("/summary", "ops")


def test_an_export_that_was_changed_is_refused(api):
    document = json.loads(api.svc.export())
    for change in ({"version": 5}, {"version": 3.0}, {"version": True}, {"format": "other"},
                   {"checksum": "0" * 64}):
        assert code(api.call("POST", "/_test/import",
                             raw=json.dumps({**document, **change}).encode())) == \
            (422, "validation_failed"), change
    stage_1_shaped = {**document, "version": 1}         # stage-2 state under version 1
    assert code(api.call("POST", "/_test/import", raw=json.dumps(stage_1_shaped).encode())) == \
        (422, "validation_failed")


# ---- the dashboard --------------------------------------------------------------------------

def test_the_dashboard_is_served_without_a_token_and_loads_nothing_else(api):
    status, page = api.svc.handle("GET", "/dashboard", {}, b"")
    assert status == 200 and isinstance(page, bytes)
    html = page.decode("utf-8")
    for testid in ("dashboard-token", "dashboard-open", "dashboard-refresh", "dashboard-error",
                   "summary-day", "summary-open-exposures", "summary-overdue",
                   "summary-exploited-open", "summary-risk", "exposures-ecosystem", "exposures"):
        assert f'data-testid="{testid}"' in html, testid
    for value in ("", "plain", "wren", "heron", "crane"):
        assert f'<option value="{value}">' in html
    assert "http://" not in html and "https://" not in html and "src=" not in html
    assert api.svc.handle("POST", "/dashboard", {}, b"")[0] == 405


# ---- no input makes the service fail ---------------------------------------------------------

ODD_VALUES = ([], {}, None, True, 1.5, -1, "", "x" * 300, [1], {"a": 1}, "1.0.0")


def odd_bodies(body: dict):
    """`body` with each field, and each field of a nested object or list entry, replaced by
    each odd value in turn."""
    for name, value in body.items():
        for odd in ODD_VALUES:
            yield {**body, name: odd}
        if isinstance(value, list) and value and isinstance(value[0], dict):
            for inner in value[0]:
                for odd in ODD_VALUES:
                    yield {**body, name: [{**value[0], inner: odd}]}


@pytest.mark.parametrize("path, token, body", [
    ("/releases", "feed", {"ecosystem": "heron", "package": "libz", "version": "1.0", "day": 0}),
    ("/yanks", "feed", {"ecosystem": "heron", "package": "libz", "version": "1.0", "day": 0}),
    ("/advisories", "feed", {"advisory_id": "A9", "ecosystem": "crane", "package": "libz",
                             "ranges": [{"introduced": "1.0", "fixed": "2.0"}],
                             "severity": 50, "likelihood": 10, "day": 0}),
    ("/deployments/d1/scans", "scanner", {"day": 0, "packages": [
        {"ecosystem": "heron", "package": "libz", "version": "1.0"}]}),
    ("/freezes", "ops", {"deployment_id": "d1", "from": 0, "until": 1, "day": 0}),
    ("/plans", "ops", {"day": 0, "slots": 1}),
    ("/deployments/d1/changes", "ops", {"day": 0, "criticality": 2, "windows": [0]}),
    ("/tokens", "ops", {"role": "feed", "token": "new-feed", "day": 0}),
    ("/advisories/A1/exploited", "feed", {"day": 0}),
])
def test_odd_values_are_refused_not_failed(api, path, token, body):
    release(api, "heron", "libz", "1.0")
    advise(api, "heron", "libz", [{"introduced": None, "fixed": "2.0"}])
    for odd in odd_bodies(body):
        status, payload = api.post(path, token, odd)
        assert status in (200, 201, 404, 409, 422), (odd, status, payload)
    for raw in (b"[]", b"null", b"1", b'"x"', b"{", b"\xff"):
        assert api.call("POST", path, token, raw=raw)[0] == 422, raw


NOT_TEXT = (1.5, 2.0, 0.5, 1e3, 1, 0, True, False, [], ["1.5"], {}, {"v": "1.5"})


@pytest.mark.parametrize("ecosystem", ["plain", "wren", "heron", "crane"])
def test_a_version_that_is_not_a_string_is_422(api, ecosystem):
    """A JSON number (or any other non-string) is not version text, even where its decimal
    spelling would be a version of the ecosystem: `1.5` is not the heron version "1.5"."""
    release(api, ecosystem, "libz", {"plain": "1.0.0", "wren": "1.0.0"}.get(ecosystem, "1.0"))
    def kept():
        state = api.get("/_test/export", None)[1]["state"]
        return {k: v for k, v in state.items() if k not in ("idem", "checksum")}
    fleet_before = kept()
    for odd in NOT_TEXT + (None,):
        for path in ("/releases", "/yanks"):
            assert code(api.post(path, "feed", {"ecosystem": ecosystem, "package": "libz",
                                                "version": odd, "day": 0})) == \
                (422, "validation_failed"), (path, odd)
        assert code(scan(api, "d1", (ecosystem, "libz", odd))) == \
            (422, "validation_failed"), ("scan", odd)
    for odd in NOT_TEXT:
        for bound in ("introduced", "fixed"):
            ranges = [{"introduced": None, "fixed": None, bound: odd}]
            assert code(advise(api, ecosystem, "libz", ranges, advisory_id="A7")) == \
                (422, "validation_failed"), (bound, odd)
    assert kept() == fleet_before                             # nothing refused was kept
    if ecosystem in ("heron", "crane"):                       # the text itself is a version
        release(api, ecosystem, "libz", "1.5", "2.0")


def test_crane_letters_keep_their_case(api):
    release(api, "crane", "libz", "1.0A")
    release(api, "crane", "libz", "1.0a")                 # another release: 201
    assert code(api.post("/releases", "feed", {"ecosystem": "crane", "package": "libz",
                                               "version": "0:1.0A-0", "day": 0})) == \
        (409, "already_released")
    assert api.post("/yanks", "feed", {"ecosystem": "crane", "package": "libz",
                                       "version": "1.0a", "day": 0})[1]["yank"]["version"] == "1.0a"
    assert order("crane", "1.0A") < order("crane", "1.0a")


# ---- the dashboard in a script engine ----------------------------------------------------------

NODE_HARNESS = r"""
const [base, script] = [process.argv[2], require("fs").readFileSync(process.argv[3], "utf8")];
class El {
  constructor(attrs) { this.attrs = {...attrs}; this.children = []; this.hidden = false;
    this._text = ""; this.value = ""; this.listeners = {}; this.className = ""; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  appendChild(c) { this.children.push(c); return c; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(""); }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  fire(t) { for (const f of this.listeners[t] || []) f({preventDefault() {}}); }
}
const ids = {}, tids = {};
for (const id of ["token", "ecosystem", "error", "fleet", "login", "refresh"]) ids[id] = new El({id});
ids.error.hidden = true; ids.fleet.hidden = true;
for (const name of ["day", "open-exposures", "overdue", "exploited-open", "risk"])
  tids["summary-" + name] = new El({});
tids.exposures = new El({});
const document = {
  getElementById: id => ids[id],
  querySelector: q => tids[/data-testid='([^']+)'/.exec(q)[1]],
  createElement: tag => new El({tag}),
};
let inflight = 0;
const urls = [];
const fetchStub = (path, options) => {
  inflight++; urls.push(path);
  return fetch(base + path, options).finally(() => { inflight--; });
};
new Function("document", "fetch", script)(document, fetchStub);
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function settle() { await sleep(5); while (inflight) await sleep(5); await sleep(20); }
function snapshot(step) {
  const rows = tids.exposures.children.map(row => {
    const id = row.getAttribute("data-testid"), out = {id};
    for (const cell of row.children) {
      const t = cell.getAttribute("data-testid");
      if (t) out[t.slice(id.length + 1)] = cell.textContent;
    }
    return out;
  });
  const summary = {};
  for (const [k, v] of Object.entries(tids)) if (k.startsWith("summary-")) summary[k] = v.textContent;
  return {step, fleet_shown: !ids.fleet.hidden, error_shown: !ids.error.hidden,
          error: ids.error.textContent, summary, rows, urls: urls.splice(0)};
}
(async () => {
  const out = [snapshot("loaded")];
  const act = async (step, f) => { f(); await settle(); out.push(snapshot(step)); };
  await act("team", () => { ids.token.value = "tok-t1"; ids.login.fire("submit"); });
  await act("ops", () => { ids.token.value = "ops"; ids.login.fire("submit"); });
  for (const eco of ["wren", "plain", "heron", "crane", ""])
    await act("select " + eco, () => { ids.ecosystem.value = eco; ids.ecosystem.fire("change"); });
  await act("select wren again", () => { ids.ecosystem.value = "wren"; ids.ecosystem.fire("change"); });
  await act("refresh", () => { ids.token.value = "typed but not opened"; ids.refresh.fire("click"); });
  await act("unknown", () => { ids.token.value = "nope"; ids.login.fire("submit"); });
  console.log(JSON.stringify(out));
})();
"""


def node_binary():
    import shutil  # pylint: disable=import-outside-toplevel
    found = shutil.which("node")
    if found:
        return found
    try:
        import playwright  # pylint: disable=import-outside-toplevel
    except ImportError:
        return None
    for name in ("node.exe", "node"):
        bundled = pathlib.Path(playwright.__file__).parent / "driver" / name
        if bundled.is_file():
            return str(bundled)
    return None


def test_the_dashboard_script_shows_what_the_service_answers(tmp_path):
    """Runs the page's own script in Node against this service over HTTP: nothing before a
    good open, an error for another token, and exactly the service's rows for each filter."""
    import re  # pylint: disable=import-outside-toplevel
    import subprocess  # pylint: disable=import-outside-toplevel
    import threading  # pylint: disable=import-outside-toplevel
    from app import dashboard  # pylint: disable=import-outside-toplevel
    from app.main import Handler, Server  # pylint: disable=import-outside-toplevel
    node = node_binary()
    if node is None:
        pytest.skip("no Node to run the dashboard script")
    svc = Service()
    c = Client(svc)
    assert c.call("POST", "/_test/reset", body=FLEET)[0] == 204
    for ecosystem, version in (("wren", "1.0.0"), ("plain", "1.0.0"), ("heron", "1.0")):
        release(c, ecosystem, "libz", version)
    for i in range(30):
        for ecosystem in ("wren", "plain"):
            assert advise(c, ecosystem, "libz", [{"introduced": None, "fixed": None}],
                          advisory_id=f"{ecosystem[0].upper()}{i:02}",
                          severity=95 if i % 3 else 30)[0] == 201
    advise(c, "heron", "libz", [{"introduced": None, "fixed": None}], advisory_id="H00")
    scan(c, "d1", ("wren", "libz", "1.0.0"), ("plain", "libz", "1.0.0"), ("heron", "libz", "1.0"))
    scan(c, "d2", ("wren", "libz", "1.0.0+build.7"))
    c.post("/advisories/W01/exploited", "feed", {"day": 3})
    c.post("/plans", "ops", {"day": 9, "slots": 0})         # some exposures are overdue now
    Handler.service = svc
    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        script = re.search(r"<script>(.*)</script>", dashboard.PAGE.decode("utf-8"), re.S)[1]
        (tmp_path / "page.js").write_text(script, encoding="utf-8")
        (tmp_path / "harness.js").write_text(NODE_HARNESS, encoding="utf-8")
        done = subprocess.run([node, str(tmp_path / "harness.js"),
                               f"http://127.0.0.1:{server.server_address[1]}",
                               str(tmp_path / "page.js")],
                              capture_output=True, text=True, timeout=60, check=False)
    finally:
        server.shutdown()
        server.server_close()
    assert done.returncode == 0, done.stderr
    steps = {s["step"]: s for s in json.loads(done.stdout)}

    def expected(ecosystem):
        query = "?limit=50" + (f"&ecosystem={ecosystem}" if ecosystem else "")
        rows = c.get(f"/exposures{query}", "ops")[1]["exposures"]
        return [{"id": f"exposure-{e['deployment_id']}/{e['advisory_id']}",
                 "package": f"{e['ecosystem']} {e['package']}", "version": e["version"],
                 "due": str(e["fix_by"]),
                 "state": "exploited" if e["exploited"] else "overdue" if e["overdue"] else "open"}
                for e in rows]

    summary = {f"summary-{k.replace('_', '-')}": str(v) for k, v in c.get("/summary", "ops")[1].items()}
    for hidden in ("loaded", "team", "unknown"):
        step = steps[hidden]
        assert not step["fleet_shown"] and step["rows"] == [] and \
            all(v == "" for v in step["summary"].values()), hidden
    assert not steps["loaded"]["error_shown"]
    for refused in ("team", "unknown"):
        assert steps[refused]["error_shown"] and steps[refused]["error"].strip(), refused
    assert steps["ops"]["fleet_shown"] and not steps["ops"]["error_shown"]
    assert steps["ops"]["summary"] == summary
    assert len(steps["ops"]["rows"]) == 50 and steps["ops"]["rows"] == expected("")
    for ecosystem in ("wren", "plain", "heron", "crane", ""):
        step = steps[f"select {ecosystem}"]
        assert step["rows"] == expected(ecosystem), ecosystem
        if ecosystem:
            assert all(r["package"].startswith(ecosystem + " ") for r in step["rows"])
    assert {r["state"] for r in steps["select wren"]["rows"]} == {"exploited", "overdue", "open"}
    # refresh keeps the opened token and the chosen ecosystem
    assert steps["refresh"]["rows"] == expected("wren") and steps["refresh"]["fleet_shown"]
    assert all("ecosystem=wren" in u for u in steps["refresh"]["urls"] if u.startswith("/exposures"))
