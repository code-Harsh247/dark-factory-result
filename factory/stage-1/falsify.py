"""Stage 1 mutation runner. All altered sources and output stay in the review worktree."""
import argparse
import ast
import concurrent.futures
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work/falsifier"
CASES = WORK / os.environ.get("FALSIFIER_RUN_DIR", "runs")
WORLD = Path("C:/band-work/starfield-buildathon-2026/challenges/exposure/test")
if not CASES.resolve().is_relative_to(WORK.resolve()):
    raise ValueError("Review output must stay inside the falsifier worktree")

MUTATIONS = {
    "eleven-ranges": ("rules.py", "1 <= len(value) <= 10", "1 <= len(value) <= 11"),
    "criticality-zero": ("rules.py", 'integer(value, "criticality", 1, 5)', 'integer(value, "criticality", 0, 5)'),
    "max-length-id": ("rules.py", "{1,64}", "{1,63}"),
    "negative-likelihood": ("core.py", '"likelihood", 0, 1000', '"likelihood", -1, 1000'),
    "default-page-off-by-one": ("core.py", 'len(pairs) > limit', 'len(pairs) >= limit'),
    "empty-windows": ("rules.py", "if not isinstance(value, list) or not value:", "if not isinstance(value, list):"),
    "no-changed-window": ("core.py", 'deployment["windows"] = list(body["windows"])', 'pass'),
    "skip-advisory-alternatives": ("rules.py", "for low, high in compiled:", "for low, high in compiled[:1]:"),
    "baseline-policy": ("planner.py", 'if chosen["name"] == "baseline":', "if True:"),
    "no-proactive": ("planner.py", 'if p["proactive"] and len(upgrades) < slots:', "if False:"),
    "last-scan-day-off": ("core.py", 'deployment["last_scan_day"] = day', 'deployment["last_scan_day"] = day + 1'),
    "day-window-off": ("planner.py", 'if day % 7 not in deployment["windows"]:', 'if (day + 1) % 7 not in deployment["windows"]:'),
    "underfill": ("planner.py", "candidates[:slots]", "candidates[:max(0, slots - 1)]"),
}


def run(cmd, folder, log_name, env=None):
    with (folder / log_name).open("w", encoding="utf-8") as log:
        return subprocess.run(cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT, env=env).returncode


def wsl_path(path):
    return "/mnt/c" + path.as_posix().removeprefix("C:")


def http_check(args, folder, log_name, url):
    shell = (
        f"cd {shlex.quote(wsl_path(folder))} && "
        f"PYTHONPATH={shlex.quote(wsl_path(WORLD))} EXPOSURE_URL={shlex.quote(url)} "
        f"~/harness-venv/bin/python {shlex.join(args)}"
    )
    return run(["wsl", "-d", "Ubuntu-24.04", "--", "bash", "-lc", shell], folder, log_name)


def functions():
    result = {}
    for file in sorted((WORK / "stage-1").glob("*/*.py")):
        if file.parent.name not in {"app", "tools"}:
            continue
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[f"empty-{file.stem}-{node.name}-{node.lineno}"] = (
                    file.relative_to(WORK / "stage-1"), node)
    return result


def setup(name, port, mode):
    screen_only = mode.endswith("-screen")
    confirm_only = mode.endswith("-confirm")
    mode = mode.removesuffix("-screen").removesuffix("-confirm")
    folder = CASES / (name + "-screen" if screen_only else name)
    folder.mkdir(parents=True, exist_ok=True)
    stage = folder / "stage-1"
    shutil.copytree(WORK / "stage-1", stage, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    shutil.copytree(WORK / "acceptance", folder / "acceptance", dirs_exist_ok=True)
    if name == "revert":
        for child in stage.iterdir():
            if child.name != "tests":
                if not child.resolve().is_relative_to(stage.resolve()):
                    raise ValueError(f"Revert target is outside the scratch stage: {child}")
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        return name, {"build": run(["docker", "build", str(stage)], folder, "build.log")}
    if mode == "empty":
        file, node = functions()[name]
        source = stage / file
        lines = source.read_text(encoding="utf-8").splitlines(keepends=True)
        first, last = node.body[0].lineno - 1, node.body[-1].end_lineno
        lines[first:last] = [" " * node.body[0].col_offset + "return None\n"]
        source.write_text("".join(lines), encoding="utf-8")
    elif name in MUTATIONS:
        file, old, new = MUTATIONS[name]
        source = stage / "app" / file
        original = source.read_text(encoding="utf-8")
        if old not in original:
            return name, {"mutation-site-missing": 2}
        source.write_text(original.replace(old, new), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(WORLD))
    if mode == "empty" and (file.parent.name == "tools" or name.startswith("empty-planner-baseline-")):
        tool = file.name if file.parent.name == "tools" else "simulate.py"
        command = [sys.executable, f"stage-1/tools/{tool}"]
        if tool == "simulate.py":
            command += ["--world", str(WORLD), "--seeds", "21", "--audit"]
            expected = "mean score"
        else:
            command += ["--help"]
            expected = "--world"
        status = run(command, folder, "tool.log", env)
        return name, {"builder-tool": status or int(expected not in
                     (folder / "tool.log").read_text(encoding="utf-8"))}
    result = {"unit": run([sys.executable, "-m", "pytest", "-q", "stage-1/tests/test_api.py"],
                          folder, "unit-confirm.log" if confirm_only else "unit.log", env)}
    if screen_only or (result["unit"] and name != "baseline"):
        return name, result
    case_id = f"{name}-{port}" + ("-confirm" if confirm_only else "")
    if confirm_only:
        port += 70
    container = "exp-s1-falsifier-" + hashlib.sha256(case_id.encode()).hexdigest()[:12]
    result["build"] = run(["docker", "build", "-q", "-t", container, str(stage)],
                          folder, "build.log")
    if result["build"]:
        return name, result
    result["start"] = run(["docker", "run", "-d", "--name", container, "--cpus", "2",
                           "--memory", "3g", "-p", f"127.0.0.1:{port}:8080",
                           container], folder, "start.log")
    if result["start"]:
        run(["docker", "rm", "-f", container], folder, "cleanup.log")
        return name, result
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(50):
            try:
                with urllib.request.urlopen(url + "/health", timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            result["health"] = 1
            return name, result
        if not confirm_only:
            args = ["acceptance/stage-1/check.py", url,
                    f"docker restart --signal KILL {container}"]
            result["contract"] = http_check(args, folder, "contract.log", url)
            if result["contract"] and "RemoteDisconnected" in (folder / "contract.log").read_text():
                (folder / "contract.log").replace(folder / "contract-transport-retry.log")
                result["contract"] = http_check(args, folder, "contract.log", url)
        if confirm_only or result["contract"] == 0:
            result["http"] = http_check(["-m", "pytest", "-q", "stage-1/tests/test_http.py"],
                                       folder, "http-confirm.log" if confirm_only else "http.log", url)
            if not confirm_only:
                result["objective"] = http_check(["acceptance/stage-1/objective.py", url],
                                                folder, "objective.log", url)
        if name in PROBES and (confirm_only or result.get("contract") == result.get("objective") == 0):
            result["ledger-probe"] = ledger_probe(url, name)
    finally:
        run(["docker", "rm", "-f", container], folder, "cleanup.log")
    if "ledger-probe" in result:
        path = wsl_path(folder)
        destination = path + "/isolated"
        if (folder / "isolated").exists():
            destination += "-" + uuid.uuid4().hex[:8]
        result["isolated"] = run(
            ["wsl", "-d", "Ubuntu-24.04", "--", "bash", "-lc",
             "cd /mnt/c/band-work/starfield-buildathon-2026 && "
             "~/harness-venv/bin/python -m harness run --track exposure "
             f"--repo {shlex.quote(path)} --stage 1 --mode isolated --out {shlex.quote(destination)}"],
            folder, "isolated.log")
    return name, result


PROBES = {"eleven-ranges", "criticality-zero", "max-length-id", "empty-windows",
          "default-page-off-by-one", "skip-advisory-alternatives", "empty-core-_reject_constant-45",
          "underfill"}


def ledger_probe(url, name, evidence="probe.log"):
    import json
    import urllib.error
    payload = {
        "advisory_id": "range-limit",
        "package": "sample",
        "day": 0,
        "ranges": [{"introduced": f"1.{n}.0", "fixed": f"1.{n}.1"} for n in range(11)],
        "severity": 90,
        "likelihood": 200,
    }

    def request(route, data=None, **headers):
        target = urllib.request.Request(url + route, None if data is None else
                                        json.dumps(data).encode(), headers)
        try:
            with urllib.request.urlopen(target, timeout=10) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    fleet = dict(teams=[dict(team_id="T", token="t")], deployments=[
        dict(deployment_id="D", team_id="T", windows=[0], criticality=3)
    ], feed_token="f", scanner_token="s", ops_token="o")
    if name in {"criticality-zero", "max-length-id", "empty-windows"}:
        field, value, expected = {
            "criticality-zero": ("criticality", 0, 422),
            "max-length-id": ("deployment_id", "D" * 64, 204),
            "empty-windows": ("windows", [], 422),
        }[name]
        fleet["deployments"][0][field] = value
        actual, _ = request("/_test/reset", fleet)
    else:
        assert request("/_test/reset", fleet)[0] == 204
        feed = {"Authorization": "Bearer f"}
        if name in {"eleven-ranges", "empty-core-_reject_constant-45"}:
            if name == "empty-core-_reject_constant-45":
                payload["ranges"] = [{"introduced": float("nan"), "fixed": "1.0.1"}]
            expected = 422
            actual, _ = request("/advisories", payload, **feed, **{"Idempotency-Key": "advisory"})
        elif name == "underfill":
            for i, version in enumerate(("1.0.0", "1.1.0")):
                assert request("/releases", dict(package="sample", version=version, day=0),
                               **feed, **{"Idempotency-Key": f"release-{i}"})[0] == 201
            for i, (low, high) in enumerate(((None, "1.1.0"), ("1.1.0", None))):
                advisory = dict(payload, advisory_id=f"A{i}", ranges=[dict(introduced=low, fixed=high)])
                assert request("/advisories", advisory, **feed, **{"Idempotency-Key": f"advisory-{i}"})[0] == 201
            scan = dict(day=0, packages=[dict(package="sample", version="1.0.0")])
            assert request("/deployments/D/scans", scan, Authorization="Bearer s",
                           **{"Idempotency-Key": "scan"})[0] == 200
            status, raw = request("/plans", dict(day=0, slots=1), Authorization="Bearer o",
                                  **{"Idempotency-Key": "plan"})
            assert status == 201
            expected, actual = 1, len(json.loads(raw)["plan"]["upgrades"])
        else:
            payload["ranges"] = payload["ranges"][:2]
            assert request("/releases", dict(package="sample", version="1.1.0", day=0),
                           **feed, **{"Idempotency-Key": "release"})[0] == 201
            assert request("/advisories", payload, **feed, **{"Idempotency-Key": "advisory"})[0] == 201
            scan = dict(day=0, packages=[dict(package="sample", version="1.1.0")])
            assert request("/deployments/D/scans", scan, Authorization="Bearer s",
                           **{"Idempotency-Key": "scan"})[0] == 200
            status, raw = request("/exposures?limit=1", Authorization="Bearer o")
            assert status == 200
            result = json.loads(raw)
            expected, actual = ((False, result["has_more"]) if name == "default-page-off-by-one"
                                else (1, len(result["exposures"])))
    message = f"{name} expected {expected}, observed {actual}"
    (CASES / name / evidence).write_text(message + "\n", encoding="utf-8")
    print(message, flush=True)
    return int(actual != expected)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["empty", "empty-tools", "mutation", "revert", "probe"])
    parser.add_argument("case", nargs="?")
    parser.add_argument("--url")
    parser.add_argument("--screen", action="store_true")
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    if args.mode == "probe":
        if args.case not in PROBES or not args.url:
            parser.error("probe requires a known case and a URL")
        return ledger_probe(args.url, args.case, "probe-baseline.log" if args.control else "probe.log")
    mode = "empty" if args.mode == "empty-tools" else args.mode
    names = {
        "empty": list(functions()), "mutation": list(MUTATIONS), "revert": ["revert"],
        "empty-tools": [name for name, (path, _) in functions().items()
                        if path.parent.name == "tools" or name.startswith("empty-planner-baseline-")],
    }[args.mode]
    if args.case:
        if args.case not in names and not (mode == "mutation" and args.case == "baseline"):
            parser.error(f"Unknown case: {args.case}")
        names = [args.case]
    start = {"empty": 19400, "mutation": 19500, "revert": 19600}[mode]
    if args.case:
        start = 19700 + (list(MUTATIONS).index(args.case) if args.case in MUTATIONS else 50)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        run_mode = mode + ("-screen" if args.screen else "-confirm" if args.confirm else "")
        futures = [pool.submit(setup, name, start + i, run_mode) for i, name in enumerate(names)]
        for future in concurrent.futures.as_completed(futures):
            name, result = future.result()
            print(name, result, flush=True)


if __name__ == "__main__":
    sys.exit(main())
