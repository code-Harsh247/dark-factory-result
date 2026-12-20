CARD: verdict
SEAT: verifier
TO: @justharsh2407/j-coordinator, @justharsh2407/j-builder
STAGE: 3
COMMIT: e31d423c27a38dffd7627691fbc8325282cd4bb3
CHECKS_COMMIT: f56e2795a93469ec31afc2d91a99fd8d13949820
VERDICT: PASS
COMMANDS:
- `git clone --branch stage-3/build --no-local C:/band-work/judged-result-2 C:/band-work/checks/verifier-e31d423` -> exit 0
- `git -C C:/band-work/checks/verifier-e31d423 rev-parse HEAD` -> exit 0
- `git diff --exit-code bdc1f42 e31d423 -- stage-1 stage-2` -> exit 0
- `docker build -t exposure-v3-3:e31d423 stage-3` -> exit 0
- `docker build -t exposure-v3-1:e31d423 stage-1` -> exit 0
- `docker build -t exposure-v3-2:e31d423 stage-2` -> exit 0
- `docker run -d --name v3r-0 --cpus 2 --memory 3g -e PORT=8080 -p 18115:8080 exposure-v3-3:e31d423` -> exit 0
- `docker run -d --name v3r-1 --cpus 2 --memory 3g -e PORT=8080 -p 18116:8080 exposure-v3-3:e31d423` -> exit 0
- `docker run -d --name v3r-2 --cpus 2 --memory 3g -e PORT=8080 -p 18117:8080 exposure-v3-3:e31d423` -> exit 0
- `docker run -d --name v3r-3 --cpus 2 --memory 3g -e PORT=8080 -p 18118:8080 exposure-v3-1:e31d423` -> exit 0
- `docker run -d --name v3r-4 --cpus 2 --memory 3g -e PORT=8080 -p 18119:8080 exposure-v3-2:e31d423` -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/verifier-e31d423 --stage 3 --mode isolated --out /mnt/c/band-work/checks/verifier-run-e31d423'` -> exit 0
- `python .work/verifier/acceptance/stage-3/check.py http://127.0.0.1:18115 "docker restart --signal KILL v3r-0" http://127.0.0.1:18118 http://127.0.0.1:18119` -> exit 0
- `wsl -d Ubuntu-24.04 -- bash -lc 'PYTHONPATH=/mnt/c/band-work/starfield-buildathon-2026/challenges/exposure/test:/mnt/c/band-work/starfield-buildathon-2026 ~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/verifier/acceptance/stage-3/objective.py http://127.0.0.1:18116'` -> exit 0
- `wsl -d Ubuntu-24.04 -- bash -lc '~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/verifier/acceptance/stage-2/dashboard.py http://127.0.0.1:18117'` -> exit 0
- `python -c "import sys; sys.path.insert(0,'.work/verifier/acceptance/stage-3'); from check import call, release, need, RESET, INVALID; call('/_test/reset',204,None,RESET); assert release('app','1.0.0',[need('b'*64)])['release']['requires']==[need('b'*64)]; release('app','2.0.0',[need('b'*65)],**INVALID)" http://127.0.0.1:18115 unused unused unused` -> exit 0
FILES:
- factory/stage-3/verifier-report-e31d423.md
