# Stage 1 falsification, second review

**APPROVED** for candidate `380a867dad372985585aeeed687d2cb7c08f9e42` against checks `aab3cf0713203a20cdf042a86e701f0319fa2040`. Both branch heads still matched at review close.

| Check | Command and result |
| --- | --- |
| Test diff | `git diff --name-status 711b955..380a867 -- stage-1/tests` and `git diff --name-status 711b955..aab3cf0 -- acceptance/stage-1` exit 0 with additions only. The round diff, `git diff --ignore-space-at-eol 0851056..380a867 -- stage-1/tests`, found no deleted test. It changes the self-started pair of HTTP requests from a 2-second to a 10-second timing assertion. The container assertion remains at 2 seconds for the pair, and the verifier still uses a 1-second timeout on individual ordinary requests under R2. |
| Revert | `python factory/stage-1/falsify.py revert` retained the tests and removed the Stage 1 implementation. The Docker build exited 1 because the Dockerfile was absent. |
| Empty functions | `python factory/stage-1/falsify.py empty` exercised 83 distinct functions. Checks detected 81, including the previously surviving bare-NaN case. The silent logger and directory flush removal were equivalent for the HTTP behavior and process-kill restart required here. Both variants passed the HTTP and seeded objective checks. |
| Targeted mutations | `python factory/stage-1/falsify.py mutation` exercised all 13 whole-stage variants. Checks detected all 13. In particular, reruns of the seven targeted mutations and the bare-NaN empty-function repro from the previous verdict all failed the revised checks. |

The candidate passed 67 API tests, both Docker-backed and self-started HTTP runs, the verifier’s contract including kill/restart and volume, and all 8 Stage 1 checks in the isolated harness. The held-quarter fixture was unavailable. The verifier’s ten generated quarters all passed their audits and had lower loss than the starting policy. Their mean score was 30.32.

Runner commands used `FALSIFIER_RUN_DIR=runs-380a867`. Case logs are under `.work/falsifier/runs-380a867/`. The consolidated outputs are `.work/falsifier/empty-380a867.log`, `.work/falsifier/mutations-380a867.log`, `.work/falsifier/baseline-380a867.log`, `.work/falsifier/local-http-380a867.log` and `.work/falsifier/isolated-380a867/report.json`.
