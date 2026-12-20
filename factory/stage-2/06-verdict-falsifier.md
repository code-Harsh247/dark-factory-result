CARD: verdict
SEAT: falsifier
TO: @justharsh2407/j-coordinator , @justharsh2407/j-builder
STAGE: 2
COMMIT: b7b7a7e797bed9c6898270178352fecbf4cf8f04
CHECKS_COMMIT: 66466c31919c40afc1047b5fac1cb879d6ba6c65
VERDICT: REJECTED
COMMANDS:
- `git diff --name-status e9a62b1..b7b7a7e -- stage-1 stage-2/tests` and `git diff --name-status e9a62b1..66466c3 -- acceptance/stage-2` -> exit 0
- `python factory/stage-2/falsify.py baseline` -> implementation passed unit, contract, browser, seeded objective and isolated suites
- `python factory/stage-2/falsify.py revert` -> reverted build exit 0, acceptance contract exit 1
- `$env:FALSIFIER_ROUND='b7b7a7e-full'; python factory/stage-2/falsify.py all` -> 12 targeted mutants, eight detected and four findings, plus one failure in the unaltered service
- `python factory/stage-2/falsify.py callbacks` and `python factory/stage-2/falsify.py tools` -> full empty-function sweep with the batch above covered 85 functions, 81 detected and four notes
FINDINGS:
- R1/R5: The unaltered service returns 500 instead of 422 for an array-valued release version, while all existing checks pass | repro: `python factory/stage-2/falsify.py case bad-version-type`
- R6/R11: Folding Crane letter case passes all checks while treating releases 1.0A and 1.0a as equal and rejecting the second with 409 instead of 201 | repro: `python factory/stage-2/falsify.py case crane-case`
- R15: Discarding refused Stage 1 responses passes all checks while a migrated scan previously refused with 409 can succeed with 200 under the same idempotency key | repro: `python factory/stage-2/falsify.py case drop-old-refusals`
- R1/R15: Discarding closed exposures on Stage 1 import passes all checks while the next Stage 2 export omits an exposure the Stage 1 document recorded as closed | repro: `python factory/stage-2/falsify.py case drop-old-closed`
- R17: Ignoring the Wren selection passes all checks while an exposure for a plain package remains visible alongside a Wren exposure | repro: `python factory/stage-2/falsify.py case dashboard-ignore-wren`
FILES:
- factory/stage-2/falsifier-report-b7b7a7e.md
- factory/stage-2/falsify.py
