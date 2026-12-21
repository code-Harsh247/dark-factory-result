"""Falsify the Stage 4 checks against isolated scratch copies."""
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
CASES = WORK / "stage4-runs" / os.environ.get("FALSIFIER_ROUND", "3f093df")
LEGACY_BASE = int(os.environ.get("FALSIFIER_LEGACY_BASE", "22600"))
LEGACY = tuple(f"http://127.0.0.1:{LEGACY_BASE + i}" for i in (3,))
LOCK = threading.Lock()
MUTATIONS = {'late-13': ('core.py', 'LATE = 14 ', 'LATE = 13 '),
 'late-15': ('core.py', 'LATE = 14 ', 'LATE = 15 '),
 'no-import-floor': ('core.py',
                     'lowest = max(s["day"] - LATE, s["base"]["day"] if s["base"] else 0)',
                     'lowest = max(s["day"] - LATE, 0)'),
 'late-scan-in-order': ('core.py',
                        '        if day < s["day"]:      # late',
                        '        if False:      # late'),
 'accepted-still-overdue': ('core.py',
                            '"overdue": day > due and until is None',
                            '"overdue": day > due'),
 'accepted-still-weighs': ('core.py',
                           '                if self.accepted_until(deployment_id, advisory_id, day) '
                           'is None:',
                           '                if True:'),
 'fix-by-current-severity': ('core.py',
                             '        due = fix_by(opened_day, self.severity_on(advisory_id, day))',
                             '        due = fix_by(opened_day, advisory["severity"])'),
 'known-keeps-late-scans': ('timeline.py',
                            '        if cutoff is None or seq < cutoff:',
                            '        if True:'),
 'known-keeps-late-flags': ('core.py', 'self.state["flagged"].get(advisory_id, 0) >= cutoff', 'False'),
 'known-below-import': ('core.py',
                        'low = max(as_of, base["day"] if base is not None else 0)',
                        'low = as_of'),
 'known-without-as-of': ('core.py',
                         '        if as_of is None:\n            raise invalid("known needs as_of")\n',
                         ''),
 'accept-any-deployment': ('core.py',
                           'deployment_id, advisory_id = body["deployment_id"], body["advisory_id"]\n'
                           '        if not self._visible(self.calling, deployment_id):',
                           'deployment_id, advisory_id = body["deployment_id"], body["advisory_id"]\n'
                           '        if deployment_id not in self.state["deployments"]:'),
 'accept-unexposed': ('core.py',
                      '        if advisory_id not in self.state["open"].get(deployment_id, {}):',
                      '        if False:'),
 'accepted-until-min': ('core.py',
                        '        return max((until for start, until in',
                        '        return min((until for start, until in'),
 'moments-by-day-only': ('timeline.py',
                         '    moments.sort(key=lambda m: m[:2])',
                         '    moments.sort(key=lambda m: m[0])'),
 'flag-withdrawn': ('core.py',
                    'advisory = self.state["advisories"][ids[0]]\n'
                    '        self._not_withdrawn(advisory)\n'
                    '        if advisory["exploited_day"]',
                    'advisory = self.state["advisories"][ids[0]]\n'
                    '        if advisory["exploited_day"]'),
 'since-ignored': ('core.py',
                   'advisory["exploited_day"] = body["day"] if since is None else since',
                   'advisory["exploited_day"] = body["day"]'),
 'before-publication-skipped': ('core.py',
                                'if since is not None and since < advisory["published_day"]:',
                                'if False:'),
 'amended-day-unset': ('core.py', '        advisory["amended_day"] = body["day"]\n', ''),
 'withdrawal-keeps-ranges': ('core.py',
                             '        self._revise(ids[0], body["day"], None)',
                             '        self._revise(ids[0], body["day"], advisory["ranges"])'),
 'summary-flags-ignore-known': ('core.py',
                                '                flagged = self.flagged(advisory_id, cutoff)',
                                '                flagged = self.flagged(advisory_id)'),
 'planner-ignores-acceptance': ('planner.py',
                                '                           self.svc.accepted_until(deployment_id, '
                                'advisory_id, self.day))',
                                '                           None)'),
 'baseline-keeps-accepted': ('planner.py',
                             '            if svc.accepted_until(deployment_id, advisory_id, day) is '
                             'not None:',
                             '            if False:'),
 'fill-counts-accepted': ('planner.py',
                          '                        svc.accepted_until(deployment_id, advisory_id, '
                          'draft.day) is not None:',
                          '                        False:'),
 'silent-teams-ignored': ('planner.py',
                          '    if p["silent"] >= 1:\n        return set()',
                          '    return set()'),
 'silent-any-report': ('planner.py',
                       'len(reported) >= p["silent_min"] and not any(reported)',
                       'len(reported) >= p["silent_min"] and not all(reported)'),
 'same-day-change-kept': ('timeline.py',
                          '        if changes and changes[-1][0] == day:\n            changes.pop()\n',
                          ''),
 'null-since': ('core.py', 'if "since" in body:', 'if body.get("since") is not None:'),
 'only-severity-or-ranges': ('core.py',
                             'if "severity" in body:',
                             'if "severity" in body and "ranges" not in body:')}
MUTATIONS["since-zero-defaults"] = (
    "core.py", 'advisory["exploited_day"] = body["day"] if since is None else since',
    'advisory["exploited_day"] = body["day"] if not since else since')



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
        for file in sorted((WORK / "stage-4").glob(glob)):
            relative = file.relative_to(WORK / "stage-4")
            before = functions(WORK / "stage-3" / relative)
            for name, node in functions(file).items():
                if name not in before or ast.dump(node) != ast.dump(before[name]):
                    result[f"empty-{file.stem}-{name}-{node.lineno}"] = (relative, node)
    return result


def probe(name, url):
    if name not in {"baseline", "null-since", "only-severity-or-ranges", "since-zero-defaults"}:
        return None
    fleet = dict(teams=[dict(team_id="T", token="team")], deployments=[
        dict(deployment_id="D", team_id="T", criticality=3, windows=[0])],
        feed_token="feed", scanner_token="scanner", ops_token="ops")
    assert request(url, "/_test/reset", fleet)[0] == 204
    advisory = dict(package="lib", advisory_id="A", day=0, severity=70,
                    likelihood=0, ranges=[dict(introduced=None, fixed=None)])
    assert request(url, "/advisories", advisory, "feed", "publish")[0] == 201
    if name in {"baseline", "null-since"}:
        status, _ = request(url, "/advisories/A/exploited", dict(day=1, since=None), "feed", "null-since")
        if name == "null-since":
            return 422, status
        assert status == 422
    if name == "since-zero-defaults":
        status, raw = request(url, "/advisories/A/exploited", dict(day=1, since=0), "feed", "zero-since")
        return (200, 0), (status, json.loads(raw).get("advisory", {}).get("exploited_day"))
    severity = 101 if name == "only-severity-or-ranges" else 90
    status, raw = request(url, "/advisories/A/amendments", dict(day=2, severity=severity,
                          ranges=[dict(introduced="1.0.0", fixed=None)]), "feed", "amend")
    if name == "only-severity-or-ranges":
        return 422, status
    return (200, 90), (status, json.loads(raw).get("advisory", {}).get("severity"))


def execute(name, port, screen):
    folder = CASES / name
    folder.mkdir(parents=True, exist_ok=True)
    for part in ("stage-1", "stage-2", "stage-3", "stage-4", "acceptance"):
        shutil.copytree(WORK / part, folder / part, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    stage = folder / "stage-4"
    if name == "revert":
        shutil.rmtree(stage / "app")
        shutil.copytree(folder / "stage-3/app", stage / "app")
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
                          "tests/test_stage2.py", "tests/test_stage3.py", "tests/test_stage4.py"], stage, "unit.log", timeout=140)}
    if screen or (stats["unit"] and name not in {"baseline", "revert"}):
        return name, stats
    tag = f"exp-falsifier-s4-{port}"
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
            stats["contract"] = wsl(f"{py} acceptance/stage-4/check.py {args}", folder, "contract.log")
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
        if name == "baseline" or "probe" in stats or name in {"same-day-change-kept", "fill-counts-accepted"} or \
                name.startswith(("empty-main-quiet_collector-", "empty-planner-_clean_set",
                                 "empty-planner-_free_joins-")):
            paths = linux(BENCH / "challenges/exposure/test") + ":" + linux(BENCH)
            stats["objective"] = wsl(f"PYTHONPATH={shlex.quote(paths)} {py} "
                                     f"acceptance/stage-4/objective.py {url}", folder, "objective.log")
            isolated = CASES / (folder.name + "-isolated-" + uuid.uuid4().hex[:8])
            stats["isolated"] = wsl(f"cd {shlex.quote(linux(BENCH))} && {py} -m harness run "
                                    f"--track exposure --repo {shlex.quote(linux(folder))} "
                                    f"--stage 4 --mode isolated --out {shlex.quote(linux(isolated))}",
                                    folder, "isolated.log")
    finally:
        run(["docker", "rm", "-f", tag], folder, "cleanup.log")
    return name, stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["baseline", "revert", "empty", "mutation", "case", "list"])
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--screen", action="store_true")
    args = parser.parse_args()
    if not CASES.resolve().is_relative_to(WORK.resolve()):
        parser.error("Scratch output must stay in the review worktree")
    if args.mode == "list":
        print("\n".join(empties()))
        return
    cases, start = {
        "baseline": (["baseline"], 22603), "revert": (["revert"], 22604),
        "mutation": (list(MUTATIONS), 22700), "empty": (list(empties()), 22800),
        "case": (args.cases, int(os.environ.get("FALSIFIER_CASE_PORT", "22900"))),
    }[args.mode]
    if args.mode == "case" and (not cases or any(n not in MUTATIONS and n not in empties() for n in cases)):
        parser.error("Unknown case")
    own = []
    try:
        if not args.screen:
            CASES.mkdir(parents=True, exist_ok=True)
            for i, addr in enumerate(LEGACY, 3):
                if service_ready(addr, seconds=0):
                    continue
                tag = f"exp-falsifier-s4-l{i}-{LEGACY_BASE}"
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
