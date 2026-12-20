# Exposure — stage 3

An HTTP service in Python 3.12 that uses only the standard library. It needs no setup and no
network at run time. Stage 3 adds the following:
- releases can say which versions of other packages they require;
- exposures name the top-level packages that bring them in (`via`);
- plans keep every requirement holding;
- `as_of` reads show exposures, the summary and a deployment as they stood at the end of an
  earlier day;
- the service can import a stage-2 export.

Stage 2's four ecosystems, shared slots, yanks, freezes and dashboard at `/dashboard` remain.

## Build and start

From this folder (`stage-3/`):

```sh
docker build -t exposure-stage-3 .
docker run -d --name exposure-stage-3 -e PORT=8080 -p 8080:8080 exposure-stage-3
curl -s http://127.0.0.1:8080/health        # 200 once ready
```

Then open `http://127.0.0.1:8080/dashboard` in a browser and enter the ops token.

The service listens on `$PORT` (default 8080). It keeps its state in `$DATA_DIR` (default
`/data` inside the container). That folder survives `docker restart`, including a restart
that kills the process. To start again from nothing, remove the container or call
`POST /_test/reset`.

## Stop

```sh
docker stop exposure-stage-3     # or: docker rm -f exposure-stage-3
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

`tests/test_stage2.py` loads the stage-1 service from `../stage-1`, and `tests/test_stage3.py`
loads it and the stage-2 service from `../stage-2`. They check that the older services' exports
continue here.

## Measuring the planner

`tools/simulate.py` plays simulated quarters in process, using the challenge's `world_3.py`.
`--stage 2` uses `world_2.py` and `--stage 1` uses `world_1.py`. `--profile shared` or
`--profile staggered` picks world_3's quarters with bundle waves.

For each quarter it prints three things:
- the loss under the starting policy as stage 3 changes it;
- the loss under the service's planner;
- the resulting score.

`tools/http_quarter.py --stage 3` plays one quarter against a running service over HTTP.

```sh
python tools/simulate.py --world <challenge>/test --seeds 1-40 --jobs 8 --audit
python tools/simulate.py --world <challenge>/test --seeds 1-12 --profile staggered
python tools/http_quarter.py --world <challenge>/test --url http://127.0.0.1:8080 --seed 3 \
    --stage 3 --restart-container exposure-stage-3 --restart-day 40
```

## Layout

- `app/versions.py`: the four ecosystems and their version syntax and order.
- `app/rules.py`: validation (including `requires`), ranges, fix-by and weight arithmetic.
- `app/deps.py`: top-level packages (`via`) and broken requirements.
- `app/core.py`: everything that keeps or reads the service's state:
  - state and routing;
  - the check order of spec §4;
  - idempotency, yanks and freezes;
  - the history kept for `as_of`;
  - reset, export and import, including stage-1 and stage-2 exports.
- `app/planner.py`: plan selection and the starting policy. It handles requirements, slot
  sharing, freezes, yanks and the exact rule-4 fill.
- `app/dashboard.py`: the dashboard page, self-contained.
- `app/store.py`: the snapshot and journal on disk, fsynced before every response.
- `app/main.py`: the HTTP server. It turns off full garbage-collector passes, which would
  pause requests on a large state.
