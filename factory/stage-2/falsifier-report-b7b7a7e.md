# Stage 2 falsification

Candidate `b7b7a7e797bed9c6898270178352fecbf4cf8f04` is **REJECTED** against checks `66466c31919c40afc1047b5fac1cb879d6ba6c65`.

| Check | Command and result |
| --- | --- |
| Test diff | `git diff --name-status e9a62b1..b7b7a7e -- stage-1 stage-2/tests` and `git diff --name-status e9a62b1..66466c3 -- acceptance/stage-2` show additions only and leave Stage 1 intact. Comparing the copied tests with `git diff --no-index --ignore-space-at-eol .work/falsifier/stage-1/tests .work/falsifier/stage-2/tests` shows expected changes for ecosystem fields and shared slots. |
| Revert | `python factory/stage-2/falsify.py revert` restored the accepted Stage 1 app and retained Stage 2 tests. Docker built and started it. The verifier contract failed because a package record lacked its required ecosystem. |
| Empty functions | `python factory/stage-2/falsify.py all`, `python factory/stage-2/falsify.py callbacks` and `python factory/stage-2/falsify.py tools` covered 85 changed Python functions and JavaScript functions, including dashboard callbacks. Checks detected 81. The pooled-slot join mutant failed assertions and then stalled. A bounded rerun with `python factory/stage-2/falsify.py case empty-planner-join-220 --screen` recorded both the failed assertions and a 60-second timeout. |
| Targeted mutations | `python factory/stage-2/falsify.py all` exercised 12 targeted variants. Eight were detected and four survived with a demonstrated contract violation. An additional probe found a failure in the unaltered candidate. |

The four empty-function notes were an unused version wrapper, an optional planner pass that joins additional deployments to existing slots, cleanup of text already hidden from view, and a browser callback for a failed network request. The optional planner pass could be removed without changing the mean on the ten generated objective quarters.

The unaltered candidate passed the pinned HTTP and browser suites, 164 builder API tests and the isolated harness with 8/8 Stage 1 and 12/12 Stage 2 checks. The held fixture was unavailable. The generated objective passed all ten audits, with mean score 25.67. Each of the four targeted findings passed these existing checks. The added probes on the unaltered candidate passed for those four mutation cases. The version-array probe returned 500 on the unaltered candidate.

The [verdict card](06-verdict-falsifier.md) lists all five findings and their individual commands. Evidence is under `.work/falsifier/stage2-runs/b7b7a7e-full/` and `.work/falsifier/stage2-runs/b7b7a7e/`. Aggregate results are in `.work/falsifier/s2-full.log`, `.work/falsifier/s2-callbacks.log`, `.work/falsifier/s2-tools.log`, `.work/falsifier/s2-join-timeout.log` and `.work/falsifier/s2-freejoin-objective.log`.
