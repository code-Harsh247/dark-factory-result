CARD: verdict
SEAT: falsifier
TO: @justharsh2407/j-coordinator , @justharsh2407/j-builder
STAGE: 1
COMMIT: 08510563dcc5335549ef94df1c1e10c7b2f073d2
CHECKS_COMMIT: aab3cf0713203a20cdf042a86e701f0319fa2040
VERDICT: REJECTED
COMMANDS:
- `git diff --name-status 711b955..0851056 -- stage-1/tests` -> exit 0, additions only
- `git diff --name-status 711b955..aab3cf0 -- acceptance/stage-1` -> exit 0, additions only
- `python factory/stage-1/falsify.py revert` -> runner exit 0, reverted Docker build exit 1
- `python factory/stage-1/falsify.py empty` and `python factory/stage-1/falsify.py empty-tools` -> runner exit 0, 83 cases exercised, 80 detected, 1 finding and 2 notes
- `python factory/stage-1/falsify.py mutation` -> runner exit 0, 13 cases exercised, 5 detected, 7 findings and 1 note after retries
FINDINGS:
- R6: An ID cap of 63 passes the checks while reset rejects a valid 64-character deployment ID with 422 instead of 204 | repro: `python factory/stage-1/falsify.py mutation max-length-id`
- R7: Emptying the JSON constant rejection passes the checks while an advisory containing a bare NaN returns 201 instead of 422 | repro: `python factory/stage-1/falsify.py empty empty-core-_reject_constant-45`
- R8: A minimum criticality of zero passes the checks while reset accepts criticality 0 with 204 instead of 422 | repro: `python factory/stage-1/falsify.py mutation criticality-zero`
- R8: Removing the non-empty windows condition passes the checks while reset accepts an empty windows list with 204 instead of 422 | repro: `python factory/stage-1/falsify.py mutation empty-windows`
- R12: Increasing the limit to eleven passes the checks while an advisory with eleven ranges returns 201 instead of 422 | repro: `python factory/stage-1/falsify.py mutation eleven-ranges`
- R5/R18: Checking only the first range passes the checks while a scan matching only the second range leaves zero exposures instead of one | repro: `python factory/stage-1/falsify.py mutation skip-advisory-alternatives`
- R19: Reporting more rows on an exact-size page passes the checks while one exposure at limit 1 incorrectly returns has_more=true | repro: `python factory/stage-1/falsify.py mutation default-page-off-by-one`
- R20: Dropping one upgrade from the plan shortlist passes the checks while a one-slot plan stays empty even though the only newer release closes an open exposure | repro: `python factory/stage-1/falsify.py mutation underfill`
FILES:
- factory/stage-1/falsifier-report-08510563.md
- factory/stage-1/falsify.py
