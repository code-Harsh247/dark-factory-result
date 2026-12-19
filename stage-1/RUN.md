# Exposure — stage 1

An HTTP service in Python 3.12, using only the standard library. It needs no setup and no
network at run time.

## Build and start

From this folder (`stage-1/`):

```sh
docker build -t exposure-stage-1 .
docker run -d --name exposure-stage-1 -e PORT=8080 -p 8080:8080 exposure-stage-1
curl -s http://127.0.0.1:8080/health        # 200 once ready
```

The service listens on `$PORT` (default 8080). It keeps its state in `$DATA_DIR` (default
`/data` inside the container). That folder survives `docker restart`, including a restart
that kills the process. To start again from nothing, remove the container or call
`POST /_test/reset`.

## Stop

```sh
docker stop exposure-stage-1     # or: docker rm -f exposure-stage-1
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

## Measuring the planner

`tools/simulate.py` plays simulated quarters in process, using the challenge's `world_1.py`.
For each quarter it prints the loss under the starting policy of spec §14, the loss under the
service's planner, and the resulting score. `tools/http_quarter.py` plays one quarter against
a running service over HTTP. It can kill and restart a container in the middle, then audit
the result.

```sh
python tools/simulate.py --world <challenge>/test --seeds 1-10 --audit
python tools/http_quarter.py --world <challenge>/test --url http://127.0.0.1:8080 --seed 3 \
    --restart-container exposure-stage-1 --restart-day 40
```

## Layout

- `app/rules.py`: validation, versions, ranges, fix-by and weight arithmetic.
- `app/core.py`: state, routing, the check order of spec §4, idempotency, reset, export and import.
- `app/planner.py`: plan selection.
- `app/store.py`: the snapshot and journal on disk, fsynced before every response.
- `app/main.py`: the HTTP server.
