# Stage 3 acceptance coverage

Checks commit `f56e2795a93469ec31afc2d91a99fd8d13949820`.

Run `python check.py STAGE3_URL RESTART_COMMAND STAGE1_URL STAGE2_URL` with disposable services. Run the Stage 2 Playwright dashboard suite against a separate Stage 3 instance. Run `objective.py STAGE3_URL` with the challenge test directory on `PYTHONPATH` and run the official isolated harness.

| Ledger | Check |
| --- | --- |
| R1 | Prior HTTP suites with Stage 3 fields projected away, retained dashboard check, and isolated harness |
| R2 | Requirement payload, absent/empty list, self/duplicate/malformed bounds and max-list rejection |
| R3 | Version alias in scan, and plan fixture with incoming and outgoing range bounds |
| R4 | Transitive paths, distinct and ordered roots, shared paths and a cycle |
| R5 | Joint plan checks both requiring clients and the compatible library target |
| R6 | Two insufficient slots versus the unique three-slot coordinated set |
| R7 | Exact historical version, ancestry, filtering, exploitation, overdue and weighted summary, including restart |
| R8 | Historical scan, criticality, windows and pre-scan null |
| R9 | Stage 2 live export/import and exact replay, ecosystem, history floor and next write |
| R10 | Independent starting policy with repeated standalone passes and fewest-upgrade dependency search |
| R11 | Held or ten generated audited quarters compared by raw loss |
