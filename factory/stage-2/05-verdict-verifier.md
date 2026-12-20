CARD: verdict
SEAT: verifier
TO: @justharsh2407/j-coordinator, @justharsh2407/j-builder
STAGE: 2
COMMIT: b7b7a7e797bed9c6898270178352fecbf4cf8f04
CHECKS_COMMIT: 66466c31919c40afc1047b5fac1cb879d6ba6c65
VERDICT: PASS
COMMANDS:
- `git clone --branch stage-2/build --no-local C:/band-work/judged-result-2 C:/band-work/checks/verifier-b7b7a7e` -> exit 0
- `git -C C:/band-work/checks/verifier-b7b7a7e rev-parse HEAD` -> exit 0
- `git diff --exit-code e9a62b1 b7b7a7e -- stage-1` -> exit 0
- `docker build -t exposure-v2:b7b7a7e stage-2` -> exit 0
- `docker build -t exposure-v2-legacy:b7b7a7e stage-1` -> exit 0
- `docker run -d --name v2-http --cpus 2 --memory 3g -e PORT=8080 -p 18085:8080 exposure-v2:b7b7a7e` -> exit 0
- `docker run -d --name v2-obj --cpus 2 --memory 3g -e PORT=8080 -p 18086:8080 exposure-v2:b7b7a7e` -> exit 0
- `docker run -d --name v2-ui --cpus 2 --memory 3g -e PORT=8080 -p 18087:8080 exposure-v2:b7b7a7e` -> exit 0
- `docker run -d --name v2-legacy --cpus 2 --memory 3g -e PORT=8080 -p 18088:8080 exposure-v2-legacy:b7b7a7e` -> exit 0
- `python .work/verifier/acceptance/stage-2/check.py http://127.0.0.1:18085 "docker restart --signal KILL v2-http" http://127.0.0.1:18088` -> exit 0
- `$env:PYTHONPATH='C:/band-work/starfield-buildathon-2026/challenges/exposure/test;C:/band-work/starfield-buildathon-2026'; python .work/verifier/acceptance/stage-2/objective.py http://127.0.0.1:18086` -> exit 0
- `wsl -d Ubuntu-24.04 -- bash -lc '~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/verifier/acceptance/stage-2/dashboard.py http://127.0.0.1:18087'` -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/verifier-b7b7a7e --stage 2 --mode isolated --out /mnt/c/band-work/checks/verifier-run-b7b7a7e'` -> exit 0
FILES:
- factory/stage-2/verifier-report-b7b7a7e.md
