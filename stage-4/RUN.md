# Exposure — stage 4

An HTTP service in Python 3.12 that uses only the standard library. It needs no setup and no
network at run time. Stage 4 adds the following:
- the feed amends advisories (`POST /advisories/{id}/amendments`) and withdraws them
  (`POST /advisories/{id}/withdrawal`), and a flag may say since when an advisory has been
  exploited;
- a scan may be dated up to 14 days before the highest day, and rewrites the days up to the
  deployment's next scan;
- exposures are worked out by moment, ordered by day and then by the order the service
  accepted the requests, so `as_of` reads show each day as it is known now;
- `known` with `as_of` shows a day as the service knew it at the end of an earlier day;
- teams and ops accept the risk of an exposure until a day (`POST /acceptances`); an accepted
  exposure weighs nothing, is not overdue and is left off plans;
- the service can import a stage-3 export.

Stage 3's requirements, `via` and `as_of`, and stage 2's four ecosystems, shared slots, yanks,
freezes and dashboard at `/dashboard`, remain.

## Build and start

From this folder (`stage-4/`):

```sh
docker build -t exposure-stage-4 .
docker run -d --name exposure-stage-4 -e PORT=8080 -p 8080:8080 exposure-stage-4
curl -s http://127.0.0.1:8080/health        # 200 once ready
```

Then open `http://127.0.0.1:8080/dashboard` in a browser and enter the ops token.

The service listens on `$PORT` (default 8080). It keeps its state in `$DATA_DIR` (default
`/data` inside the container). That folder survives `docker restart`, including a restart
that kills the process. To start again from nothing, remove the container or call
`POST /_test/reset`.

## Stop

```sh
docker stop exposure-stage-4     # or: docker rm -f exposure-stage-4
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

`tests/test_stage2.py`, `tests/test_stage3.py` and `tests/test_stage4.py` load the stage-1,
stage-2 and stage-3 services from `../stage-1`, `../stage-2` and `../stage-3`. They check that
the older services' exports continue here. `tests/test_http4.py` kills the service with every
stage-4 request in its state and checks that it starts again with the same answers.

## Measuring the planner

`tools/simulate.py` plays simulated quarters in process, using the challenge's `world_4.py`.
`--stage 3`, `--stage 2` and `--stage 1` use the earlier worlds. `--profile shared`,
`--profile staggered` or `--profile interrupted` picks the quarters with bundle waves, and
for `interrupted` also teams that carry out no upgrades for several days.

For each quarter it prints three things:
- the loss under the starting policy as stage 4 changes it;
- the loss under the service's planner;
- the resulting score.

`tools/http_quarter.py` plays one stage-4 quarter against a running service over HTTP.

```sh
python tools/simulate.py --world <challenge>/test --seeds 1-40 --jobs 8 --audit
python tools/simulate.py --world <challenge>/test --seeds 1-12 --profile interrupted --jobs 3
python tools/http_quarter.py --world <challenge>/test --url http://127.0.0.1:8080 --seed 3 \
    --restart-container exposure-stage-4 --restart-day 40
```

## Layout

- `app/versions.py`: the four ecosystems and their version syntax and order.
- `app/rules.py`: validation (including `requires`), ranges, fix-by and weight arithmetic.
- `app/deps.py`: top-level packages (`via`) and broken requirements.
- `app/core.py`: everything that keeps or reads the service's state:
  - state and routing;
  - the check order of spec §4;
  - idempotency, yanks and freezes;
  - the ordered log of accepted requests behind `as_of` and `known`: scans, advisory
    revisions, flags and acceptances;
  - reset, export and import, including stage-1, stage-2 and stage-3 exports.
- `app/timeline.py`: a deployment's exposures by moment, rebuilt when a late scan arrives.
- `app/planner.py`: plan selection and the starting policy. It handles requirements, slot
  sharing, freezes, yanks, accepted exposures and the exact rule-4 fill.
- `app/dashboard.py`: the dashboard page, self-contained.
- `app/store.py`: the snapshot and journal on disk, fsynced before every response.
- `app/main.py`: the HTTP server. It turns off full garbage-collector passes, which would
  pause requests on a large state.
