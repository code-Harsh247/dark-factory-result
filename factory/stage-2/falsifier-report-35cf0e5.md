# Stage 2 falsification, second review

**REJECTED** for candidate `35cf0e5344bc42e4af0a9c86c0f9239e04949f4f` against checks `66466c31919c40afc1047b5fac1cb879d6ba6c65`. The candidate itself rejects both array and numeric versions with HTTP 422. A new mutation exposed a gap in the revised tests.

| Check | Command and result |
| --- | --- |
| Test diff | `git diff --ignore-space-at-eol b7b7a7e..35cf0e5 -- stage-2/tests` adds Crane cases and strengthens the import fixture, malformed inputs and dashboard coverage. The earlier open-exposure, replay and package checks remain in the migration test. `git diff --exit-code e9a62b1..35cf0e5 -- stage-1` exits 0. |
| Revert | `python factory/stage-2/falsify.py revert` restored the accepted Stage 1 implementation under the Stage 2 tests. Docker built and started it. The verifier contract failed on the missing ecosystem field. |
| Empty functions | `python factory/stage-2/falsify.py empty --screen` detected both changed version functions, `order` and `_order`. The previous review exercised the unchanged application and browser functions with the full contract checks. |
| Targeted mutations | `python factory/stage-2/falsify.py mutation` detected all 13 variants in the batch, including the four prior surviving mutants and a recreation of the original cache-before-validation defect. A separate `case coerce-float-version` run brought the total to 14 variants and exposed one survivor. |

The unaltered candidate passed the builder API tests, the verifier HTTP and browser suites, the isolated harness and all ten seeded objective quarters. The held fixture was unavailable. The float-coercion mutant passed those same checks while returning HTTP 201 to a release with numeric `version: 1.5`. The added probe expected HTTP 422, which the unaltered candidate returned. The current odd-value test allows HTTP 201 for this case.

Run `python factory/stage-2/falsify.py case coerce-float-version` from the workspace after pinning the reviewed refs in `.work/falsifier`. Evidence is in `.work/falsifier/stage2-runs/35cf0e5-float/coerce-float-version/`, its sibling `coerce-float-version-isolated/report.json`, and `.work/falsifier/s2-35-float-control.log`. The batch histories are in `.work/falsifier/s2-35-mutations.log` and `.work/falsifier/s2-35-empty.log`.
