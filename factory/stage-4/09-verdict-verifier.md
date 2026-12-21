CARD: verdict
SEAT: verifier
TO: @justharsh2407/j-coordinator, @justharsh2407/j-builder
STAGE: 4
COMMIT: 8fa9b81b1ed11a945eca7bc8f613877df37d015d
CHECKS_COMMIT: 4ddf59051d13f5263d6265dbd7c99d058bafa69c
VERDICT: PASS
COMMANDS:
- `git clone --branch stage-4/build --no-local C:/band-work/judged-result-2 C:/band-work/checks/verifier-8fa9b81` -> exit 0
- `git -C C:/band-work/checks/verifier-8fa9b81 rev-parse HEAD` -> exit 0
- `git diff --exit-code 489e8fa 8fa9b81 -- stage-1 stage-2 stage-3` -> exit 0
- `docker build -t exposure-v4-4:8fa9b81 stage-4` -> exit 0
- `docker build -t exposure-v4-3:8fa9b81 stage-3` -> exit 0
- `docker run -d --name v4r-0 --cpus 2 --memory 3g -e PORT=8080 -p 18125:8080 exposure-v4-4:8fa9b81` -> exit 0
- `docker run -d --name v4r-1 --cpus 2 --memory 3g -e PORT=8080 -p 18126:8080 exposure-v4-4:8fa9b81` -> exit 0
- `docker run -d --name v4r-2 --cpus 2 --memory 3g -e PORT=8080 -p 18127:8080 exposure-v4-4:8fa9b81` -> exit 0
- `docker run -d --name v4r-3 --cpus 2 --memory 3g -e PORT=8080 -p 18128:8080 exposure-v4-3:8fa9b81` -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/verifier-8fa9b81 --stage 4 --mode isolated --out /mnt/c/band-work/checks/verifier-run-8fa9b81'` -> exit 0
- `python .work/verifier/acceptance/stage-4/check.py http://127.0.0.1:18125 "docker restart --signal KILL v4r-0" http://127.0.0.1:18128` -> exit 0
- `wsl -d Ubuntu-24.04 -- bash -lc 'PYTHONPATH=/mnt/c/band-work/starfield-buildathon-2026/challenges/exposure/test:/mnt/c/band-work/starfield-buildathon-2026 ~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/verifier/acceptance/stage-4/objective.py http://127.0.0.1:18126'` -> exit 0
- `wsl -d Ubuntu-24.04 -- bash -lc '~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/verifier/acceptance/stage-2/dashboard.py http://127.0.0.1:18127'` -> exit 0
- `python -c "import sys; sys.path.insert(0,'.work/verifier/acceptance/stage-4'); from check import A, advisory, base, call, exposure, VULNERABLE; call('/_test/reset',204,None,base.RESET); base.release('1.0.0'); row=advisory(0)['advisory']; base.scan('Z',0,VULNERABLE); call(A+'/amendments',422,'feed',dict(day=1,severity=101,ranges=row['ranges']),error='validation_failed'); assert call(A)['advisory']==row; assert call(A+'/exploited',200,'feed',dict(day=1,since=0))['advisory']['exploited_day']==0; assert exposure(0)[0]['exploited']" http://127.0.0.1:18125 unused unused` -> exit 0
FILES:
- factory/stage-4/verifier-report-8fa9b81.md
