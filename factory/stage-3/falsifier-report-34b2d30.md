# Stage 3 falsification

**REJECTED** for candidate `34b2d3041d1a9c4215388d87fe6906ed4871fb36` against checks `f56e2795a93469ec31afc2d91a99fd8d13949820`. The unaltered candidate accepts a requirement whose package name is 64 characters. The tests still pass when that permitted value is refused.

| Check | Command and result |
| --- | --- |
| Test diff | `git diff --name-status bdc1f42..34b2d30 -- stage-1 stage-2 stage-3/tests` and `git diff --name-status bdc1f42..f56e279 -- acceptance/stage-3` show additions only. Comparing the copied tests with `git diff --no-index .work/falsifier/stage-2/tests .work/falsifier/stage-3/tests` shows the added release and exposure fields, the export-format revision and added Stage 3 coverage. Earlier stage files match their accepted revisions. |
| Revert | `python factory/stage-3/falsify.py revert` restored the Stage 2 implementation under Stage 3. Docker built and started it. The Stage 3 contract exited 1 on a missing dependency field. |
| Empty functions | `python factory/stage-3/falsify.py empty --screen` exercised 65 changed Python functions. Unit and tool checks detected 59, including three that timed out after 90 seconds. The direct HTTP follow-up detected the emptied server entry point at readiness, bringing the total to 60. |
| Targeted mutations | `python factory/stage-3/falsify.py mutation` and `python factory/stage-3/falsify.py case requirement-name-max` exercised 13 variants. Checks detected 11. The two ancestry mutants were detected by the generated-quarter audit. Dropping the second fill was equivalent in the tested contract. The requirement-name mutant was the only finding. |

The empty-function notes cover an unused dependency helper, a garbage-collector setting, optional joins to existing slots, and two functions behind an off-by-default planner option. A port collision in one empty-function follow-up was resolved by rerunning it on a separate port. Removing the second fill did not change the generated-quarter result. Any closing set that fits after optional upgrades could be combined with the same deployment's optional moves and would have fit before those upgrades were added.

The candidate passed 346 API tests, the HTTP contract, the inherited browser suite and the isolated harness with 8/8 Stage 1, 12/12 Stage 2 and 6/6 Stage 3 checks. The held fixture was unavailable. The ten generated quarters all passed with mean score 39.85. The requirement-name mutant passed these same checks while returning 422 to the added valid-release probe, where the unaltered candidate returned 201.

The [verdict card](06-verdict-falsifier.md) includes the repro. Logs are under `.work/falsifier/stage3-runs/` and named summaries match `.work/falsifier/s3-*.log`. The live mutant probe is `.work/falsifier/stage3-runs/34b2d30-extra/requirement-name-max/probe.log`. Its isolated run attaches a report in a sibling directory.
