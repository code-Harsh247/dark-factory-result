# Stage 1 falsification

Candidate `08510563dcc5335549ef94df1c1e10c7b2f073d2` is **REJECTED**. Checks were pinned to `aab3cf0713203a20cdf042a86e701f0319fa2040`. Both branches still named those revisions at review close.

| Check | Command from the repository root | Result |
| --- | --- | --- |
| Test diff | `git diff --name-status 711b955..0851056 -- stage-1/tests` and `git diff --name-status 711b955..aab3cf0 -- acceptance/stage-1` | Both exit 0. All four files were additions. |
| Revert | `python factory/stage-1/falsify.py revert` | The initial tree has no Stage 1 implementation. With the new tests retained, the Docker build exits 1 because the Dockerfile is absent. |
| Empty functions | `python factory/stage-1/falsify.py empty` and `python factory/stage-1/falsify.py empty-tools` | 83 distinct functions. Checks detected 80, including the builder simulator detecting its emptied reference policy. Bare NaN survived. Suppressing an already silent logger and skipping a directory flush had no observable effect under the specified process-kill restart. |
| Targeted mutations | `python factory/stage-1/falsify.py mutation` | 13 mutants. Five were detected. Seven survived and violated a ledger requirement. Disabling optional proactive upgrades was a note because loss still beat the starting policy in all ten measured quarters, with a mean score of 21.2. |

Each finding below passed the pinned HTTP contract, restart, import, concurrent and volume checks, all ten seeded objective quarters, the builder unit and HTTP checks, and all eight Stage 1 checks in the official isolated harness. The unaltered candidate met every added probe. The held-quarter fixture was unavailable, so the pinned objective script used its generated seeds 41–50. Some parallel Windows builder HTTP runs exceeded their timing assertion on the candidate and mutants. The affected finding cases passed that same test on Linux against the Docker service.

| Ledger | Observation in the mutated service |
| --- | --- |
| R6 | Reset refused a 64-character deployment ID. |
| R7 | Advisory publication accepted bare NaN as a range endpoint. |
| R8 | Reset accepted criticality 0 or an empty window list in separate cases. |
| R12 | Advisory publication accepted eleven ranges. |
| R5/R18 | A scan matching the second advisory range failed to open an exposure. |
| R19 | One exposure at a page limit of one reported another page. |
| R20 | A one-slot plan made no upgrade even though an eligible upgrade would close an open exposure. |

The [verdict card](06-verdict-falsifier.md) lists one repro per finding. Per-case evidence is under `.work/falsifier/runs/<case>/`, including `contract.log`, `objective.log`, `isolated/report.json`, `probe.log`, and `probe-baseline.log`. Batch and retry summaries are in `.work/falsifier/`.
