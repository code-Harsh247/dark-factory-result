CARD: verdict
SEAT: verifier
TO: @justharsh2407/j-coordinator, @justharsh2407/j-builder
STAGE: 3
COMMIT: 34b2d3041d1a9c4215388d87fe6906ed4871fb36
CHECKS_COMMIT: f56e2795a93469ec31afc2d91a99fd8d13949820
VERDICT: PASS
COMMANDS:
- `git clone --branch stage-3/build --no-local C:/band-work/judged-result-2 C:/band-work/checks/verifier-34b2d30` -> exit 0
- `git -C C:/band-work/checks/verifier-34b2d30 rev-parse HEAD` -> exit 0
- `git diff --exit-code bdc1f42 34b2d30 -- stage-1 stage-2` -> exit 0
- `docker build -t exposure-v3-3:34b2d30 stage-3` -> exit 0
- `docker build -t exposure-v3-1:34b2d30 stage-1` -> exit 0
- `docker build -t exposure-v3-2:34b2d30 stage-2` -> exit 0
- `docker run -d --name v3-0 --cpus 2 --memory 3g -e PORT=8080 -p 18115:8080 exposure-v3-3:34b2d30` -> exit 0
- `docker run -d --name v3-1 --cpus 2 --memory 3g -e PORT=8080 -p 18116:8080 exposure-v3-3:34b2d30` -> exit 0
- `docker run -d --name v3-2 --cpus 2 --memory 3g -e PORT=8080 -p 18117:8080 exposure-v3-3:34b2d30` -> exit 0
- `docker run -d --name v3-3 --cpus 2 --memory 3g -e PORT=8080 -p 18118:8080 exposure-v3-1:34b2d30` -> exit 0
- `docker run -d --name v3-4 --cpus 2 --memory 3g -e PORT=8080 -p 18119:8080 exposure-v3-2:34b2d30` -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/verifier-34b2d30 --stage 3 --mode isolated --out /mnt/c/band-work/checks/verifier-run-34b2d30'` -> exit 0
- `python .work/verifier/acceptance/stage-3/check.py http://127.0.0.1:18115 "docker restart --signal KILL v3-0" http://127.0.0.1:18118 http://127.0.0.1:18119` -> exit 0
- `wsl -d Ubuntu-24.04 -- bash -lc 'PYTHONPATH=/mnt/c/band-work/starfield-buildathon-2026/challenges/exposure/test:/mnt/c/band-work/starfield-buildathon-2026 ~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/verifier/acceptance/stage-3/objective.py http://127.0.0.1:18116'` -> exit 0
- `wsl -d Ubuntu-24.04 -- bash -lc '~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/verifier/acceptance/stage-2/dashboard.py http://127.0.0.1:18117'` -> exit 0
FILES:
- factory/stage-3/verifier-report-34b2d30.md
