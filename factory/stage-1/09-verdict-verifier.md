CARD: verdict
SEAT: verifier
TO: @justharsh2407/j-coordinator, @justharsh2407/j-builder
STAGE: 1
COMMIT: 380a867dad372985585aeeed687d2cb7c08f9e42
CHECKS_COMMIT: aab3cf0713203a20cdf042a86e701f0319fa2040
VERDICT: PASS
COMMANDS:
- `git clone --branch stage-1/build --no-local C:/band-work/judged-result-2 C:/band-work/checks/verifier-380a867` -> exit 0
- `git -C C:/band-work/checks/verifier-380a867 rev-parse HEAD` -> exit 0
- `docker build -t exposure-s1-verifier-380a867 .` -> exit 0
- `docker run -d --name exposure-s1-v380 --cpus 2 --memory 3g -e PORT=8080 -p 127.0.0.1:18083:8080 exposure-s1-verifier-380a867` -> exit 0
- `docker run -d --name exposure-s1-vobj380 --cpus 2 --memory 3g -e PORT=8080 -p 127.0.0.1:18084:8080 exposure-s1-verifier-380a867` -> exit 0
- `python .work/verifier/acceptance/stage-1/check.py http://127.0.0.1:18083 "docker restart --signal KILL exposure-s1-v380"` -> exit 0
- `PYTHONPATH=C:/band-work/starfield-buildathon-2026/challenges/exposure/test python .work/verifier/acceptance/stage-1/objective.py http://127.0.0.1:18084` -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/verifier-380a867 --stage 1 --mode isolated --out /mnt/c/band-work/checks/verifier-run-380a867'` -> exit 0
FILES:
- factory/stage-1/verifier-report-380a867.md
