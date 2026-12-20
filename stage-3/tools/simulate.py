"""Measure planning policies on simulated quarters, in process (no HTTP).

    python tools/simulate.py --world <folder holding world_1.py> --seeds 1-10 \
        [--policy '{"alpha": 0.5}'] [--size default|largest] [--audit]

Prints each seed's loss under the starting policy (spec §14) and under the chosen policy, and
the score the measuring code would give: 100 * (start - loss) / start, floored at 0.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import importlib
import json
import pathlib
import sys
import time
from urllib.parse import urlencode

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.core import Service  # noqa: E402


class InProcess:
    """The simulator's service interface, answered by a `Service` in this process."""

    def __init__(self, world, policy=None):
        self.world, self.svc, self.calls, self.slowest = world, Service(policy=policy), 0, 0.0

    def reset(self, body):
        status, payload = self.svc.handle("POST", "/_test/reset", {}, json.dumps(body).encode())
        if status != 204:
            raise self.world.WorldError(f"reset {status} {payload}")

    def _timed(self, *args):
        started = time.perf_counter()
        status, payload = self.svc.handle(*args)
        self.calls += 1
        self.slowest = max(self.slowest, time.perf_counter() - started)
        return status, (json.loads(payload) if isinstance(payload, bytes) else json.loads(json.dumps(payload))) if payload is not None else None

    def post(self, path, token, body, key):
        return self._timed("POST", path, {"authorization": f"Bearer {token}",
                                          "idempotency-key": key}, json.dumps(body).encode())

    def get(self, path, token, **params):
        status, payload = self._timed("GET", f"{path}?{urlencode(params)}",
                                      {"authorization": f"Bearer {token}"}, b"")
        if status != 200:
            raise self.world.WorldError(f"GET {path} {status} {payload}")
        return payload


def seeds_of(text: str) -> list:
    out = []
    for part in text.split(","):
        low, _, high = part.partition("-")
        out += list(range(int(low), int(high or low) + 1))
    return out


def run(world, quarter, policy, audit=False, stage=3):
    service = InProcess(world, policy)
    played = world.World(quarter, service, stage)
    played.play()
    if audit:
        world.audit(played)
    return played.result.loss, service.slowest


def one(args, seed: int) -> tuple:
    """(seed, starting-policy loss, policy loss, slowest answer) of one quarter."""
    sys.path.insert(0, args.world)
    world = importlib.import_module(f"world_{args.stage}")
    sizes = {}
    if args.size == "largest":
        big = world.largest(args.profile) if args.stage >= 3 else world.largest()
        sizes = {k: big[k] for k in ("deployments", "teams", "packages", "advisories", "days")}
    elif args.size == "small":
        sizes = {"deployments": 30, "teams": 4, "packages": 30, "advisories": 100, "days": 45}
    if args.stage >= 3:
        sizes["profile"] = args.profile
    quarter = world.make_quarter(seed, **sizes)
    if args.slots is not None:
        for events in quarter["days"]:
            events["slots"] = args.slots
    cache = pathlib.Path(args.cache) if args.cache else None
    known = json.loads(cache.read_text()) if cache and cache.is_file() else {}
    name = f"{args.stage}/{args.size}/{args.slots}/{seed}" + \
        (f"/{args.profile}" if args.stage >= 3 and args.profile != "standard" else "")
    start = known.get(name)
    if start is None:
        start, _ = run(world, json.loads(json.dumps(quarter)), {"name": "baseline"},
                       stage=args.stage)
    loss, slowest = run(world, json.loads(json.dumps(quarter)), json.loads(args.policy),
                        args.audit, args.stage)
    return seed, name, start, loss, slowest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--world", required=True)
    parser.add_argument("--seeds", default="1-5")
    parser.add_argument("--policy", default="{}")
    parser.add_argument("--size", default="default", choices=("default", "largest", "small"))
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--slots", type=int, default=None, help="override every day's slots")
    parser.add_argument("--stage", type=int, default=3)
    parser.add_argument("--profile", default="standard",
                        help="stage 3 quarter profile: standard, shared or staggered")
    parser.add_argument("--jobs", type=int, default=1, help="quarters played at once")
    parser.add_argument("--cache", default="", help="JSON file keeping starting-policy losses")
    args = parser.parse_args()
    seeds = seeds_of(args.seeds)
    if args.jobs > 1:
        with concurrent.futures.ProcessPoolExecutor(args.jobs) as pool:
            results = list(pool.map(one, [args] * len(seeds), seeds))
    else:
        results = [one(args, seed) for seed in seeds]
    scores = []
    cache = pathlib.Path(args.cache) if args.cache else None
    known = json.loads(cache.read_text()) if cache and cache.is_file() else {}
    for seed, name, start, loss, slowest in results:
        known[name] = start
        score = round(100 * min(1.0, max(0.0, (start - loss) / start)), 1)
        scores.append(score)
        print(f"seed {seed}: start {start} loss {loss} score {score} slowest {slowest:.3f}s",
              flush=True)
    if cache:
        cache.write_text(json.dumps(known, sort_keys=True))
    print(f"mean score {sum(scores) / len(scores):.2f} over {len(scores)} seeds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
