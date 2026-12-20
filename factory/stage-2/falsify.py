"""Exercise Stage 2 verifications against single changes in scratch copies."""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work/falsifier"
CASES = WORK / "stage2-runs" / os.environ.get("FALSIFIER_ROUND", "b7b7a7e")
BENCH = Path("C:/band-work/starfield-buildathon-2026")
LEGACY = "exp-falsifier-stage2-legacy"
LEGACY_LOCK = threading.Lock()
MUTATIONS = {
    "wren-numeric-older": ("versions.py", "identifiers.append((1, int(identifier)))",
                           "identifiers.append((-1, int(identifier)))"),
    "heron-padding": ("versions.py", "while numbers and numbers[-1] == 0:",
                      "while False:"),
    "crane-tilde": ("versions.py", 'if char == "~":\n        return -1',
                    'if char == "~":\n        return 1'),
    "crane-case": ("versions.py", "return ord(char)", "return ord(char.lower())"),
    "crane-revision-zero": ("versions.py", '_part(revision or "0")', '_part(revision or "1")'),
    "drop-old-refusals": ("core.py", 'out = dict(state)',
                          'out = dict(state)\n    out["idem"] = {caller: {k: v for k, v in keys.items() if v["status"] < 400} for caller, keys in state["idem"].items()}'),
    "drop-old-closed": ("core.py", 'out["closed"] = [tagged(e) for e in state["closed"]]',
                        'out["closed"] = []'),
    "ignore-ecosystem-filter": ("core.py", 'if ecosystem is None or e["ecosystem"] == ecosystem',
                                'if True'),
    "skip-last-frozen-day": ("core.py", ' <= day <= ', ' <= day < '),
    "first-closure-disabled": ("planner.py", '_close_rest(plan_, found, slots)',
                               'pass'),
    "dashboard-limit-49": ("dashboard.py", 'exposures.slice(0, 50)', 'exposures.slice(0, 49)'),
    "dashboard-ignore-wren": ("dashboard.py", 'select.value ? "&ecosystem="',
                              'select.value && select.value !== "wren" ? "&ecosystem="'),
}
if "return _order(ecosystem, text)" in (WORK / "stage-2/app/versions.py").read_text(encoding="utf-8"):
    MUTATIONS["cache-before-validation"] = ("versions.py", "def order(ecosystem, text):",
                                            "@functools.lru_cache(maxsize=1 << 16)\ndef order(ecosystem, text):")
    MUTATIONS["coerce-float-version"] = ("versions.py", "    if not isinstance(ecosystem, str)",
                                         "    if isinstance(text, float):\n        text = str(text)\n"
                                         "    if not isinstance(ecosystem, str)")
    MUTATIONS["coerce-number-version"] = ("versions.py", "    if not isinstance(ecosystem, str)",
                                          "    if type(text) in (int, float):\n        text = str(text)\n"
                                          "    if not isinstance(ecosystem, str)")


def linux(path):
    return "/mnt/c" + path.as_posix().removeprefix("C:")


def run(args, folder, log, env=None, timeout=None):
    with (folder / log).open("w", encoding="utf-8") as output:
        try:
            return subprocess.run(args, cwd=folder, env=env, stdout=output,
                                  stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            output.write(f"Timed out after {timeout} seconds\n")
            return 124


def wsl(command, folder, log):
    prefix = f"cd {shlex.quote(linux(folder))} && "
    return run(["wsl", "-d", "Ubuntu-24.04", "--", "bash", "-lc", prefix + command], folder, log)


def harness(folder):
    case = linux(folder)
    output = CASES / (folder.name + "-isolated")
    if output.exists():
        output = output.with_name(output.name + "-" + uuid.uuid4().hex[:8])
    destination = linux(output)
    return wsl(
        f"cd {shlex.quote(linux(BENCH))} && ~/harness-venv/bin/python -m harness run "
        f"--track exposure --repo {shlex.quote(case)} --stage 2 --mode isolated "
        f"--out {shlex.quote(destination)}", folder, "isolated.log")


def function_map(path):
    if not path.is_file():
        return {}
    return {node.name: node for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.FunctionDef)}


def empty_cases():
    cases = {}
    for glob in ("app/*.py", "tools/*.py"):
        for file in sorted((WORK / "stage-2").glob(glob)):
            relative = file.relative_to(WORK / "stage-2")
            previous = function_map(WORK / "stage-1" / relative)
            for name, node in function_map(file).items():
                if name not in previous or ast.dump(node) != ast.dump(previous[name]):
                    cases[f"empty-{file.stem}-{name}-{node.lineno}"] = relative, node
    return cases


def js_cases():
    source = (WORK / "stage-2/app/dashboard.py").read_text(encoding="utf-8")
    return {f"empty-js-{match[1]}": (match[0], match[2])
            for match in re.finditer(r"^  function (\w+)(\([^\n]*\)) \{\n.*?^  \}", source,
                                     re.M | re.S)}


def callbacks(source):
    start = source.index("<script>")
    script = source[start:source.index("</script>")]
    tokens = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[{}]""")
    result = {}
    for match in re.finditer(r"\bfunction\s*\([^)]*\)\s*\{", script):
        depth = 1
        for token in tokens.finditer(script, match.end()):
            depth += (token[0] == "{") - (token[0] == "}")
            if depth == 0:
                label = f"empty-js-callback-{source.count(chr(10), 0, start + match.start()) + 1}"
                result[label] = start + match.end(), start + token.start()
                break
    return result


def request(url, path, payload=None, token=None, key="input"):
    headers = {} if token is None else {"Authorization": "Bearer " + token}
    if payload is not None:
        headers["Idempotency-Key"] = key
    req = Request(url + path, None if payload is None else json.dumps(payload).encode(), headers)
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def service_ready(url):
    for _ in range(50):
        try:
            if request(url, "/health")[0] == 200:
                return True
        except OSError:
            pass
        time.sleep(0.1)
    return False


def probe(name, url, legacy):
    if name not in {"crane-case", "drop-old-refusals", "bad-version-type", "drop-old-closed",
                    "coerce-float-version", "coerce-number-version"}:
        return None
    fleet = dict(teams=[dict(team_id="T", token="team")], deployments=[
        dict(deployment_id="D", team_id="T", criticality=3, windows=[0])],
        feed_token="feed", scanner_token="scanner", ops_token="ops")
    target = legacy if name in {"drop-old-refusals", "drop-old-closed"} else url
    assert request(target, "/_test/reset", fleet)[0] == 204
    if name == "crane-case":
        def release(version, key):
            return request(url, "/releases", dict(ecosystem="crane", package="sample",
                           version=version, day=0), "feed", key)[0]
        assert release("1.0A", "upper") == 201
        return 201, release("1.0a", "lower")
    if name in {"bad-version-type", "coerce-float-version", "coerce-number-version"}:
        version = {"bad-version-type": [], "coerce-float-version": 1.5,
                   "coerce-number-version": 2}[name]
        return 422, request(url, "/releases", dict(ecosystem="heron", package="sample",
                            version=version, day=0), "feed")[0]
    if name == "drop-old-refusals":
        body = dict(day=0, packages=[dict(package="sample", version="1.0.0")])
        expected = request(legacy, "/deployments/D/scans", body, "scanner", "old-refusal")
        assert expected[0] == 409
        assert request(legacy, "/releases", dict(package="sample", version="1.0.0", day=0),
                       "feed", "after")[0] == 201
        _, export = request(legacy, "/_test/export")
        assert request(url, "/_test/import", json.loads(export))[0] == 204
        return expected, request(url, "/deployments/D/scans", body, "scanner", "old-refusal")
    for version in ("1.0.0", "2.0.0"):
        assert request(legacy, "/releases", dict(package="sample", version=version, day=0),
                       "feed", version)[0] == 201
    advisory = dict(advisory_id="A", package="sample", day=0, severity=90, likelihood=0,
                    ranges=[dict(introduced=None, fixed="2.0.0")])
    assert request(legacy, "/advisories", advisory, "feed")[0] == 201
    for day, version in enumerate(("1.0.0", "2.0.0")):
        scan = dict(day=day, packages=[dict(package="sample", version=version)])
        assert request(legacy, "/deployments/D/scans", scan, "scanner", version)[0] == 200
    _, export = request(legacy, "/_test/export")
    assert request(url, "/_test/import", json.loads(export))[0] == 204
    _, upgraded = request(url, "/_test/export")
    expected = [dict(row, ecosystem="plain") for row in json.loads(export)["state"]["closed"]]
    return expected, json.loads(upgraded)["state"]["closed"]


def browser_probe(url):
    from playwright.sync_api import sync_playwright

    fleet = dict(teams=[dict(team_id="T", token="team")], deployments=[
        dict(deployment_id="D", team_id="T", criticality=3, windows=[0])],
        feed_token="feed", scanner_token="scanner", ops_token="ops")
    assert request(url, "/_test/reset", fleet)[0] == 204
    packages = []
    for ecosystem in ("plain", "wren"):
        package = dict(ecosystem=ecosystem, package="sample", version="1.0.0")
        assert request(url, "/releases", dict(package, day=0), "feed", ecosystem)[0] == 201
        packages.append(package)
        advisory = dict(advisory_id=ecosystem, ecosystem=ecosystem, package="sample",
                        day=0, severity=90, likelihood=0,
                        ranges=[dict(introduced=None, fixed="2.0.0")])
        assert request(url, "/advisories", advisory, "feed", f"A-{ecosystem}")[0] == 201
    assert request(url, "/deployments/D/scans", dict(day=0, packages=packages), "scanner")[0] == 200
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url + "/dashboard")
        page.get_by_test_id("dashboard-token").fill("ops")
        page.get_by_test_id("dashboard-open").click()
        page.get_by_test_id("exposure-D/plain").wait_for()
        with page.expect_response(lambda response: "/exposures?" in response.url):
            page.get_by_test_id("exposures-ecosystem").select_option("wren")
        page.wait_for_timeout(150)
        rows = page.get_by_test_id("exposures").locator("tr").count()
        print(f"Expected 1 wren row, observed {rows}")
        return int(rows != 1)


def execute(name, port, screen=False):
    folder = CASES / name
    folder.mkdir(parents=True, exist_ok=True)
    for part, src in (("stage-1", WORK / "stage-1"), ("stage-2", WORK / "stage-2"),
                      ("acceptance", WORK / "acceptance")):
        shutil.copytree(src, folder / part, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    stage = folder / "stage-2"
    if name == "revert":
        shutil.copytree(folder / "stage-1/app", stage / "app", dirs_exist_ok=True)
        (stage / "app/versions.py").unlink()
        (stage / "app/dashboard.py").unlink()
    if name in MUTATIONS:
        file, old, new = MUTATIONS[name]
        file = stage / "app" / file
        original = file.read_text(encoding="utf-8")
        if old not in original:
            return name, {"mutation-site-missing": 2}
        file.write_text(original.replace(old, new), encoding="utf-8")
    if name in empty_cases():
        relative, node = empty_cases()[name]
        file = stage / relative
        lines = file.read_text(encoding="utf-8").splitlines(keepends=True)
        first, last = node.body[0].lineno - 1, node.body[-1].end_lineno
        lines[first:last] = [" " * node.body[0].col_offset + "return None\n"]
        file.write_text("".join(lines), encoding="utf-8")
        if relative.parent.name == "tools":
            args = [sys.executable, str(file), "--world", str(BENCH / "challenges/exposure/test")]
            if file.name == "simulate.py":
                status = run([*args, "--seeds", "1", "--jobs", "1", "--audit"], stage, "tool.log")
                signal = "mean score"
            else:
                status = run([*args, "--help"], stage, "tool.log")
                signal = "--world"
            return name, {"tool": status or int(signal not in
                          (stage / "tool.log").read_text(encoding="utf-8"))}
    if name in js_cases():
        old, args = js_cases()[name]
        file = stage / "app/dashboard.py"
        file.write_text(file.read_text(encoding="utf-8").replace(
            old, f"  function {name.removeprefix('empty-js-')}{args} {{ return; }}"), encoding="utf-8")
    if name.startswith("empty-js-callback-"):
        file = stage / "app/dashboard.py"
        source = file.read_text(encoding="utf-8")
        first, last = callbacks(source)[name]
        file.write_text(source[:first] + " return; " + source[last:], encoding="utf-8")
    status = {"unit": run([sys.executable, "-m", "pytest", "-v", "-p", "no:cacheprovider",
                           "--basetemp", str(folder / "pytest-tmp"),
                           "tests/test_api.py", "tests/test_stage2.py"], stage, "unit.log", timeout=60)}
    if screen or (status["unit"] and name not in {"baseline", "revert", "bad-version-type"}):
        return name, status
    container = "exp-falsifier-s2-" + str(port)
    status["build"] = run(["docker", "build", "-q", "-t", container, str(stage)], folder, "build.log")
    if status["build"]:
        return name, status
    status["start"] = run(["docker", "run", "-d", "--name", container, "--cpus", "2",
                            "--memory", "3g", "-p", f"127.0.0.1:{port}:8080", container], folder, "start.log")
    if status["start"]:
        return name, status
    url, legacy = f"http://127.0.0.1:{port}", "http://127.0.0.1:19829"
    try:
        if not service_ready(url):
            status["health"] = 1
            return name, status
        py = "~/harness-venv/bin/python"
        browser_first = name.startswith(("empty-js-", "dashboard-"))
        if browser_first:
            status["dashboard"] = wsl(f"{py} acceptance/stage-2/dashboard.py {url}", folder, "dashboard.log")
            if status["dashboard"]:
                return name, status
            if name.startswith("empty-js-callback-"):
                return name, status
        args = shlex.join([url, f"docker restart --signal KILL {container}", legacy])
        with LEGACY_LOCK:
            status["contract"] = wsl(f"{py} acceptance/stage-2/check.py {args}", folder, "contract.log")
            if status["contract"]:
                return name, status
            observed = probe(name, url, legacy)
        if not browser_first:
            status["dashboard"] = wsl(f"{py} acceptance/stage-2/dashboard.py {url}", folder, "dashboard.log")
            if status["dashboard"]:
                return name, status
        if name == "baseline":
            expected, actual = probe("bad-version-type", url, legacy)
            (folder / "probe.log").write_text(f"Expected {expected!r}, observed {actual!r}\n")
            status["probe"] = int(expected != actual)
            expected, actual = probe("coerce-float-version", url, legacy)
            (folder / "float-probe.log").write_text(f"Expected {expected!r}, observed {actual!r}\n")
            status["float-probe"] = int(expected != actual)
            status["builder-http"] = wsl(f"EXPOSURE_URL={url} {py} -m pytest -q "
                                         "stage-2/tests/test_http.py", folder, "builder-http.log")
        if observed is not None:
            expected, actual = observed
            (folder / "probe.log").write_text(f"Expected {expected!r}, observed {actual!r}\n")
            status["probe"] = int(expected != actual)
        if name == "dashboard-ignore-wren":
            script = shlex.quote(linux(Path(__file__).resolve()))
            status["probe"] = wsl(f"{py} {script} browser-probe {url}", folder, "probe.log")
        if name in {"baseline", "bad-version-type"} or "probe" in status:
            paths = linux(BENCH / "challenges/exposure/test") + ":" + linux(BENCH)
            status["objective"] = wsl(f"PYTHONPATH={shlex.quote(paths)} {py} "
                                      f"acceptance/stage-2/objective.py {url}", folder, "objective.log")
            status["isolated"] = harness(folder)
    finally:
        run(["docker", "rm", "-f", container], folder, "cleanup.log")
    return name, status


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "browser-probe":
        sys.exit(browser_probe(sys.argv[2]))
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["baseline", "revert", "empty", "mutation", "case",
                                         "all", "callbacks", "tools"])
    parser.add_argument("case", nargs="?")
    parser.add_argument("--screen", action="store_true")
    args = parser.parse_args()
    if not CASES.resolve().is_relative_to(WORK.resolve()):
        parser.error("Scratch directory escaped the review worktree")
    callback_cases = callbacks((WORK / "stage-2/app/dashboard.py").read_text(encoding="utf-8"))
    case_set = {
        "baseline": ["baseline"], "revert": ["revert"], "empty": [*empty_cases(), *js_cases()],
        "mutation": list(MUTATIONS), "case": [args.case],
        "all": ["bad-version-type", *MUTATIONS, *empty_cases(), *js_cases()],
        "callbacks": list(callback_cases),
        "tools": [name for name, (path, _) in empty_cases().items() if path.parent.name == "tools"],
    }[args.mode]
    if args.mode == "case" and args.case not in {*MUTATIONS, *empty_cases(), *js_cases(),
                                                  *callback_cases, "bad-version-type"}:
        parser.error("Unknown case")
    start = {"baseline": 19830, "revert": 19831, "mutation": 19900, "empty": 20000,
             "case": 20100, "all": 20200, "callbacks": 20400, "tools": 20500}[args.mode]
    own_legacy = False
    legacy_url = "http://127.0.0.1:19829"
    needs_legacy = (not args.screen and args.mode not in {"callbacks", "tools"}
                    and not (args.case or "").startswith("empty-js-callback-"))
    try:
        if needs_legacy and not service_ready(legacy_url):
            CASES.mkdir(parents=True, exist_ok=True)
            if run(["docker", "build", "-q", "-t", LEGACY, str(WORK / "stage-1")],
                   CASES, "legacy-build.log"):
                parser.error("Legacy image build failed, see legacy-build.log")
            if run(["docker", "run", "-d", "--name", LEGACY, "-p", "127.0.0.1:19829:8080", LEGACY],
                   CASES, "legacy-start.log"):
                parser.error("Legacy image launch failed, see legacy-start.log")
            own_legacy = True
            if not service_ready(legacy_url):
                parser.error("Legacy service did not become ready")
        # The contract and migration probes serialize their use of the legacy fixture.
        with ThreadPoolExecutor(max_workers=3) as pool:
            for name, result in pool.map(lambda job: execute(*job, args.screen),
                                         [(name, start + i) for i, name in enumerate(case_set)]):
                print(name, result, flush=True)
    finally:
        if own_legacy:
            run(["docker", "rm", "-f", LEGACY], CASES, "legacy-cleanup.log")


if __name__ == "__main__":
    main()
