"""Play one simulated quarter against a running service over HTTP and audit it.

    python tools/http_quarter.py --world <folder holding world_4.py> --url http://127.0.0.1:18080 \
        --seed 3 [--restart-container NAME --restart-day 40] [--size largest] [--stage 4] \
        [--profile interrupted]
"""
from __future__ import annotations

import argparse
import importlib
import subprocess
import sys
import time


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--world", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--size", default="default", choices=("default", "largest"))
    parser.add_argument("--restart-container")
    parser.add_argument("--restart-day", type=int, default=30)
    parser.add_argument("--stage", type=int, default=4)
    parser.add_argument("--profile", default="standard",
                        help="from stage 3 on: standard, shared, staggered or (stage 4) "
                             "interrupted")
    args = parser.parse_args()
    sys.path.insert(0, args.world)
    world = importlib.import_module(f"world_{args.stage}")
    sizes = {}
    if args.size == "largest":
        sizes = world.largest(args.profile) if args.stage >= 3 else world.largest()
        sizes = {k: sizes[k] for k in ("deployments", "teams", "packages", "advisories", "days")}
    if args.stage >= 3:
        sizes["profile"] = args.profile
    quarter = world.make_quarter(args.seed, **sizes)
    http = world.Http(args.url)
    played = world.World(quarter, http, args.stage)
    started = time.monotonic()
    while not played.finished():
        if args.restart_container and played.day == args.restart_day:
            subprocess.run(["docker", "restart", "--signal", "KILL", args.restart_container],
                           check=True, capture_output=True)
            http.reconnect()
            deadline = time.monotonic() + 60
            while True:
                try:
                    if http.client.get("/health").status_code == 200:
                        break
                except Exception:  # pylint: disable=broad-exception-caught
                    pass
                assert time.monotonic() < deadline, "no health after restart"
                time.sleep(0.2)
            played.replay_last()
        played.step()
    world.audit(played)
    print(f"seed {args.seed}: loss {played.result.loss} calls {http.calls} "
          f"slowest {http.slowest:.3f}s took {time.monotonic() - started:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
