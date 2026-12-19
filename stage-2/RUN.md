# Exposure — stage 2

An HTTP service in Python 3.12 that uses only the standard library. It needs no setup and no
network at run time. Stage 2 adds four package ecosystems with their own version orders,
upgrades that share a slot, yanks, freezes, import of a stage-1 export, and an operations
dashboard at `/dashboard`.

## Build and start

From this folder (`stage-2/`):

```sh
docker build -t exposure-stage-2 .
docker run -d --name exposure-stage-2 -e PORT=8080 -p 8080:8080 exposure-stage-2
curl -s http://127.0.0.1:8080/health        # 200 once ready
```

Then open `http://127.0.0.1:8080/dashboard` in a browser and enter the ops token.

The service listens on `$PORT` (default 8080). It keeps its state in `$DATA_DIR` (default
`/data` inside the container). That folder survives `docker restart`, including a restart
that kills the process. To start again from nothing, remove the container or call
`POST /_test/reset`.

## Stop

```sh
docker stop exposure-stage-2     # or: docker rm -f exposure-stage-2
```

## Without Docker

```sh
PORT=8080 DATA_DIR=./data python -m app.main
```

## Tests

You need Python 3.11+ with `pytest` and `httpx`.

```sh
python -m pytest -q tests                                   # in-process API and HTTP checks
EXPOSURE_URL=http://127.0.0.1:8080 python -m pytest -q tests/test_http.py   # against a container
```

`tests/test_stage2.py` loads the stage-1 service from `../stage-1` to check that its export
continues here. That test is skipped if the folder is missing.

## Measuring the planner

`tools/simulate.py` plays simulated quarters in process, using the challenge's `world_2.py`
(`--stage 1` uses `world_1.py`). For each quarter it prints three things: the loss under the
starting policy as stage 2 extends it, the loss under the service's planner, and the
resulting score. `tools/http_quarter.py` plays one quarter against a running service over HTTP.

```sh
python tools/simulate.py --world <challenge>/test --seeds 1-40 --jobs 8 --audit
python tools/http_quarter.py --world <challenge>/test --url http://127.0.0.1:8080 --seed 3 \
    --restart-container exposure-stage-2 --restart-day 40
```

## Layout

- `app/versions.py`: the four ecosystems and their version syntax and order.
- `app/rules.py`: validation, ranges, fix-by and weight arithmetic.
- `app/core.py`: state, routing, the check order of spec §4, idempotency, yanks, freezes,
  reset, export and import (including stage-1 exports).
- `app/planner.py`: plan selection (slot sharing, freezes, yanks) and the starting policy.
- `app/dashboard.py`: the dashboard page, self-contained.
- `app/store.py`: the snapshot and journal on disk, fsynced before every response.
- `app/main.py`: the HTTP server.
