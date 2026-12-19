"""Measure planning policies on simulated quarters, in process (no HTTP).

    python tools/simulate.py --world <folder holding world_1.py> --seeds 1-10 \
        [--policy '{"alpha": 0.5}'] [--size default|largest] [--audit]

Prints each seed's loss under the starting policy (spec §14) and under the chosen policy, and
the score the measuring code would give: 100 * (start - loss) / start, floored at 0.
"""
from __future__ import annotations

import argparse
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


def run(world, quarter, policy, audit=False, stage=2):
    service = InProcess(world, policy)
    played = world.World(quarter, service, stage)
    played.play()
    if audit:
        world.audit(played)
    return played.result.loss, service.slowest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--world", required=True)
    parser.add_argument("--seeds", default="1-5")
    parser.add_argument("--policy", default="{}")
    parser.add_argument("--size", default="default", choices=("default", "largest"))
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--slots", type=int, default=None, help="override every day's slots")
    parser.add_argument("--stage", type=int, default=2)
    args = parser.parse_args()
    sys.path.insert(0, args.world)
    world = importlib.import_module(f"world_{args.stage}")
    policy = json.loads(args.policy)
    scores = []
    for seed in seeds_of(args.seeds):
        sizes = world.largest() if args.size == "largest" else {}
        if sizes:
            sizes = {"deployments": sizes["deployments"], "teams": sizes["teams"],
                     "packages": sizes["packages"], "advisories": sizes["advisories"],
                     "days": sizes["days"]}
        quarter = world.make_quarter(seed, **sizes)
        if args.slots is not None:
            for events in quarter["days"]:
                events["slots"] = args.slots
        start, _ = run(world, json.loads(json.dumps(quarter)), {"name": "baseline"},
                       stage=args.stage)
        loss, slowest = run(world, json.loads(json.dumps(quarter)), policy, args.audit,
                            args.stage)
        score = round(100 * min(1.0, max(0.0, (start - loss) / start)), 1)
        scores.append(score)
        print(f"seed {seed}: start {start} loss {loss} score {score} slowest {slowest:.3f}s",
              flush=True)
    print(f"mean score {sum(scores) / len(scores):.2f} over {len(scores)} seeds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
