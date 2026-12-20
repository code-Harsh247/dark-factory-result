"""Falsify the Stage 3 checks against isolated scratch copies."""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import sys
import threading
import time
from urllib.request import urlopen
import uuid

ROOT = Path(__file__).resolve().parents[2]
UTIL = runpy.run_path(str(ROOT / "factory/stage-2/falsify.py"))
WORK, BENCH = UTIL["WORK"], UTIL["BENCH"]
run, wsl, linux = UTIL["run"], UTIL["wsl"], UTIL["linux"]
request = UTIL["request"]
CASES = WORK / "stage3-runs" / os.environ.get("FALSIFIER_ROUND", "34b2d30")
LEGACY_BASE = int(os.environ.get("FALSIFIER_LEGACY_BASE", "20600"))
LEGACY = tuple(f"http://127.0.0.1:{LEGACY_BASE + i}" for i in (1, 2))
LOCK = threading.Lock()
MUTATIONS = {
    "short-requirements": (
        "rules.py", "MOST_REQUIRES = 10", "MOST_REQUIRES = 9"),
    "requirement-name-max": (
        "rules.py", '        package_name(one["package"], "requirement package")',
        '        package_name(one["package"], "requirement package")\n'
        '        if len(one["package"]) == 64:\n'
        '            raise invalid("requirement package is too long")'),
    "allow-self-requirement": (
        "rules.py", 'if one["package"] == own:', "if False:"),
    "via-direct-only": (
        "deps.py", "stack.extend(edges[key])", "if key == top: stack.extend(edges[key])"),
    "via-satisfied-only": (
        "deps.py", "for dep, _ in needs(key, at) if dep in running",
        "for dep, bounds in needs(key, at) if dep in running and inside(running[dep], bounds)"),
    "skip-outgoing": (
        "planner.py", "for dep, wanted in needs(key, moved[key][0]):", "for dep, wanted in ():"),
    "skip-incoming": (
        "planner.py", "for user in users.get(key, ()):", "for user in ():"),
    "no-sets": (
        "planner.py", "    if not fewest:\n        return search(dict(seed), None, set())",
        "    return search(dict(seed), 0, set())"),
    "no-final-fill": (
        "planner.py", "    fill(draft, value)\n    return draft.upgrades()",
        "    return draft.upgrades()"),
    "exploited-any-day": (
        "core.py", '"exploited": exploited is not None and exploited <= day',
        '"exploited": exploited is not None'),
    "same-day-first": (
        "core.py", "    if line and line[-1][0] == day:\n        line.pop()",
        "    if line and line[-1][0] == day:\n        return"),
    "floor-zero": (
        "core.py", 'out["history"] = {"floor": state["day"]',
        'out["history"] = {"floor": None'),
    "drop-imported-refusals": (
        "core.py", '    out["requires"] = {}\n    out["history"]',
        '    out["requires"] = {}\n'
        '    out["idem"] = {caller: {key: event for key, event in keys.items() '
        'if event["status"] < 400} for caller, keys in out["idem"].items()}\n'
        '    out["history"]'),
}


def service_ready(url, seconds=60):
    deadline = time.monotonic() + seconds
    while True:
        try:
            with urlopen(url + "/health", timeout=0.4) as response:
                if response.status == 200:
                    return True
        except OSError:
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


def functions(path):
    if not path.exists():
        return {}
    result = {}

    def visit(nodes, prefix=""):
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                qualified = prefix + node.name
                if isinstance(node, ast.FunctionDef):
                    result[qualified] = node
                visit(node.body, qualified + ".")

    visit(ast.parse(path.read_text(encoding="utf-8")).body)
    return result


def empties():
    result = {}
    for glob in ("app/*.py", "tools/*.py"):
        for file in sorted((WORK / "stage-3").glob(glob)):
            relative = file.relative_to(WORK / "stage-3")
            before = functions(WORK / "stage-2" / relative)
            for name, node in functions(file).items():
                if name not in before or ast.dump(node) != ast.dump(before[name]):
                    result[f"empty-{file.stem}-{name}-{node.lineno}"] = (relative, node)
    return result


def probe(name, url):
    if name not in {"via-satisfied-only", "via-direct-only", "drop-imported-refusals",
                    "requirement-name-max"}:
        return None
    fleet = dict(teams=[dict(team_id="T", token="team")], deployments=[
        dict(deployment_id="D", team_id="T", criticality=3, windows=[0])],
        feed_token="feed", scanner_token="scanner", ops_token="ops")
    target = LEGACY[1] if name == "drop-imported-refusals" else url
    assert request(target, "/_test/reset", fleet)[0] == 204
    if name == "requirement-name-max":
        release = dict(ecosystem="wren", package="app", version="1.0.0", day=0,
                       requires=[dict(package="b" * 64, range=dict(introduced=None, fixed=None))])
        return 201, request(url, "/releases", release, "feed")[0]
    scan = dict(day=0, packages=[dict(ecosystem="wren", package="lib", version="1.0.0")])
    if name == "drop-imported-refusals":
        expected = request(target, "/deployments/D/scans", scan, "scanner", "old")
        assert expected[0] == 409
    lib = dict(ecosystem="wren", package="lib", version="1.0.0", day=0)
    assert request(target, "/releases", lib, "feed", "lib")[0] == 201
    if name == "drop-imported-refusals":
        _, old_export = request(target, "/_test/export")
        assert request(url, "/_test/import", json.loads(old_export))[0] == 204
        return expected, request(url, "/deployments/D/scans", scan, "scanner", "old")
    upstream = "lib"
    bound = "2.0.0"
    if name == "via-direct-only":
        mid = dict(ecosystem="wren", package="mid", version="1.0.0", day=0)
        req = [dict(package="lib", range=dict(introduced=None, fixed=None))]
        assert request(url, "/releases", dict(mid, requires=req), "feed", "mid")[0] == 201
        scan["packages"].append({key: mid[key] for key in ("package", "version", "ecosystem")})
        upstream, bound = "mid", None
    app = dict(ecosystem="wren", package="app", version="1.0.0", day=0,
               requires=[dict(package=upstream, range=dict(introduced=bound, fixed=None))])
    assert request(url, "/releases", app, "feed", "app")[0] == 201
    scan["packages"].append(dict(ecosystem="wren", package="app", version="1.0.0"))
    assert request(url, "/deployments/D/scans", scan, "scanner")[0] == 200
    advisory = dict(ecosystem="wren", package="lib", advisory_id="A", day=0, severity=70,
                    likelihood=0, ranges=[dict(introduced=None, fixed=None)])
    assert request(url, "/advisories", advisory, "feed")[0] == 201
    status, raw = request(url, "/exposures", token="ops")
    assert status == 200
    return ["app"], json.loads(raw)["exposures"][0]["via"]


def execute(name, port, screen):
    folder = CASES / name
    folder.mkdir(parents=True, exist_ok=True)
    for part in ("stage-1", "stage-2", "stage-3", "acceptance"):
        shutil.copytree(WORK / part, folder / part, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    stage = folder / "stage-3"
    if name == "revert":
        shutil.copytree(folder / "stage-2/app", stage / "app", dirs_exist_ok=True)
        (stage / "app/deps.py").unlink()
    if name in MUTATIONS:
        file, old, new = MUTATIONS[name]
        source = stage / "app" / file
        before = source.read_text(encoding="utf-8")
        if old not in before:
            return name, {"site-missing": 2}
        source.write_text(before.replace(old, new, 1), encoding="utf-8")
    if name.startswith("empty-"):
        relative, node = empties()[name]
        source = stage / relative
        lines = source.read_text(encoding="utf-8").splitlines(keepends=True)
        lines[node.body[0].lineno - 1:node.body[-1].end_lineno] = [
            " " * node.body[0].col_offset + "return None\n"]
        source.write_text("".join(lines), encoding="utf-8")
        if relative.parent.name == "tools":
            world = str(BENCH / "challenges/exposure/test")
            args = [sys.executable, str(source), "--world", world]
            if source.name == "simulate.py":
                rc = run([*args, "--seeds", "1", "--jobs", "1", "--size", "small", "--audit"],
                         stage, "tool.log", timeout=100)
                marker = "mean score"
            else:
                rc = run([*args, "--help"], stage, "tool.log", timeout=30)
                marker = "--world"
            return name, {"tool": rc or int(marker not in (stage / "tool.log").read_text())}
    stats = {"unit": run([sys.executable, "-m", "pytest", "-x", "-v", "-p", "no:cacheprovider",
                          "--basetemp", str(folder / "pytest-tmp"), "tests/test_api.py",
                          "tests/test_stage2.py", "tests/test_stage3.py",], stage, "unit.log", timeout=90)}
    if screen or (stats["unit"] and name not in {"baseline", "revert"}):
        return name, stats
    tag = f"exp-falsifier-s3-{port}"
    stats["build"] = run(["docker", "build", "-q", "-t", tag, str(stage)], folder, "build.log")
    if stats["build"]:
        return name, stats
    stats["start"] = run(["docker", "run", "-d", "--name", tag, "--cpus", "2", "--memory", "3g",
                          "-p", f"127.0.0.1:{port}:8080", tag], folder, "start.log")
    if stats["start"]:
        return name, stats
    url = f"http://127.0.0.1:{port}"
    try:
        if not service_ready(url):
            stats["health"] = 1
            return name, stats
        py = "~/harness-venv/bin/python"
        args = shlex.join([url, f"docker restart --signal KILL {tag}", *LEGACY])
        with LOCK:
            stats["contract"] = wsl(f"{py} acceptance/stage-3/check.py {args}", folder, "contract.log")
            if stats["contract"]:
                return name, stats
            observed = probe(name, url)
        stats["dashboard"] = wsl(f"{py} acceptance/stage-2/dashboard.py {url}", folder, "dashboard.log")
        if stats["dashboard"]:
            return name, stats
        if observed is not None:
            expected, actual = observed
            (folder / "probe.log").write_text(f"Expected {expected!r}, observed {actual!r}\n")
            stats["probe"] = int(expected != actual)
        if name == "baseline" or "probe" in stats or name == "no-final-fill" or \
                name.startswith(("empty-main-quiet_collector-", "empty-planner-_clean_set",
                                 "empty-planner-_free_joins-")):
            paths = linux(BENCH / "challenges/exposure/test") + ":" + linux(BENCH)
            stats["objective"] = wsl(f"PYTHONPATH={shlex.quote(paths)} {py} "
                                     f"acceptance/stage-3/objective.py {url}", folder, "objective.log")
            isolated = CASES / (folder.name + "-isolated-" + uuid.uuid4().hex[:8])
            stats["isolated"] = wsl(f"cd {shlex.quote(linux(BENCH))} && {py} -m harness run "
                                    f"--track exposure --repo {shlex.quote(linux(folder))} "
                                    f"--stage 3 --mode isolated --out {shlex.quote(linux(isolated))}",
                                    folder, "isolated.log")
    finally:
        run(["docker", "rm", "-f", tag], folder, "cleanup.log")
    return name, stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["baseline", "revert", "empty", "mutation", "case"])
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--screen", action="store_true")
    args = parser.parse_args()
    if not CASES.resolve().is_relative_to(WORK.resolve()):
        parser.error("Scratch output must stay in the review worktree")
    cases, start = {
        "baseline": (["baseline"], 20603), "revert": (["revert"], 20604),
        "mutation": (list(MUTATIONS), 20700), "empty": (list(empties()), 20800),
        "case": (args.cases, int(os.environ.get("FALSIFIER_CASE_PORT", "20900"))),
    }[args.mode]
    if args.mode == "case" and (not cases or any(n not in MUTATIONS and n not in empties() for n in cases)):
        parser.error("Unknown case")
    own = []
    try:
        if not args.screen:
            CASES.mkdir(parents=True, exist_ok=True)
            for i, addr in enumerate(LEGACY, 1):
                if service_ready(addr, seconds=0):
                    continue
                tag = f"exp-falsifier-s3-l{i}-{LEGACY_BASE}"
                port = LEGACY_BASE + i
                if run(["docker", "build", "-q", "-t", tag, str(WORK / f"stage-{i}")],
                       CASES, f"legacy-{i}-build.log"):
                    parser.error(f"Stage {i} fixture build failed")
                if run(["docker", "run", "-d", "--name", tag, "-p", f"127.0.0.1:{port}:8080", tag],
                       CASES, f"legacy-{i}-start.log"):
                    parser.error(f"Stage {i} fixture start failed")
                own.append(tag)
                if not service_ready(addr):
                    parser.error(f"Stage {i} fixture did not become ready")
        with ThreadPoolExecutor(max_workers=3) as pool:
            pending = [pool.submit(execute, name, start + i, args.screen) for i, name in enumerate(cases)]
            for future in as_completed(pending):
                name, result = future.result()
                print(name, result, flush=True)
    finally:
        if own:
            run(["docker", "rm", "-f", *own], CASES, "legacy-cleanup.log")


if __name__ == "__main__":
    main()
