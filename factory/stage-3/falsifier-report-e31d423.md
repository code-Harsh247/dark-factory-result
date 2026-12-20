# Stage 3 falsification

**APPROVED** for `e31d423c27a38dffd7627691fbc8325282cd4bb3` against checks `f56e2795a93469ec31afc2d91a99fd8d13949820`.

| Check | Result |
| --- | --- |
| Test diff | `git diff --numstat 34b2d30..e31d423` showed 24 lines added to one test file. `git diff --exit-code bdc1f42..e31d423 -- stage-1 stage-2 acceptance` exited 0. The added tests exercise valid and invalid package-name boundaries in all four ecosystems and exposure ancestry for a 64-character package. |
| Implementation revert | `python factory/stage-3/falsify.py revert` built and started the restored Stage 2 implementation. The Stage 3 HTTP contract exited 1 because the release endpoint refused the `requires` field. |
| Empty functions | No application or tool functions changed. The prior `empty --screen` sweep covered 65 functions. The new `case empty-rules-requires_of-142 --screen` run detected the emptied parser with a unit-test failure. The earlier five notes are recorded in [the initial report](falsifier-report-34b2d30.md). |
| Targeted mutations | `python factory/stage-3/falsify.py mutation` detected 12 of 13 variants. The repeated `case requirement-name-max --screen` failed at HTTP 422 where the regression test requires 201. The audited generated-quarter checks detected both ancestry variants. |

Removing the planner's second fill is equivalent. Optional upgrades only add moves to a plan. A closing set that fits after those moves would also have fit before them by including any optional moves on the same deployment. The ten quarter results were identical.

The baseline passed 350 tests, the HTTP contract, the inherited browser checks and the isolated harness (8/8 Stage 1, 12/12 Stage 2 and 6/6 Stage 3). The held fixture was unavailable. The ten generated quarters each beat the starting policy and averaged 39.85. Runner logs are under `.work/falsifier/stage3-runs/e31d423*`. The [verdict card](10-verdict-falsifier.md) records the exact invocations.
