# Stage 4 acceptance coverage

Checks commit `4ddf59051d13f5263d6265dbd7c99d058bafa69c`.

Run `python check.py STAGE4_URL RESTART_COMMAND STAGE3_URL` against disposable services. Run `objective.py STAGE4_URL` with the challenge test directory on `PYTHONPATH`. Run the inherited dashboard suite against a separate instance and run the official isolated harness.

| Ledger | Check |
| --- | --- |
| R1 | Earlier-stage directory diff, inherited dashboard and isolated harness stages 1–4 |
| R2 | Amendment payload, required key, replay and withdrawn guard |
| R3 | Withdrawal shape, replay and effective closure |
| R4 | Advisory publication, amendment and withdrawal metadata |
| R5 | Backdated exploitation and invalid/before-publication dates |
| R6 | Same-day scans and amendments, exposure close/reopen and original opening day |
| R7 | Severity-dependent deadlines in current and historical views |
| R8 | 14-day boundary, same-day late replacement and most recent scan day |
| R9 | Known-day acceptance prefix, retroactive exploitation, validation and restart |
| R10 | Ownership, unknown exposure, invalid interval and replay |
| R11 | Overlapping and inclusive acceptances, zero risk, non-overdue status and restored patch obligation after expiry |
| R12 | Plan leaves deployment state to scanner; simulator exercises failure |
| R13 | Live Stage 3 export, exact replay, preserved history and import floors |
| R14 | Baseline omits accepted exposures and applies simulator upgrade failures |
| R15 | Held or ten generated quarters, including interrupted profile, audited and compared by raw loss |
