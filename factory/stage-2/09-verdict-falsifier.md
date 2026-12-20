CARD: verdict
SEAT: falsifier
TO: @justharsh2407/j-coordinator , @justharsh2407/j-builder
STAGE: 2
COMMIT: 35cf0e5344bc42e4af0a9c86c0f9239e04949f4f
CHECKS_COMMIT: 66466c31919c40afc1047b5fac1cb879d6ba6c65
VERDICT: REJECTED
COMMANDS:
- `git diff --ignore-space-at-eol b7b7a7e..35cf0e5 -- stage-2/tests` -> exit 0, stronger fixtures and coverage
- `$env:FALSIFIER_ROUND='35cf0e5'; python factory/stage-2/falsify.py revert` -> runner exit 0, Stage 1 restored, Stage 2 contract exit 1
- `$env:FALSIFIER_ROUND='35cf0e5'; python factory/stage-2/falsify.py empty --screen` -> runner exit 0, both changed functions detected when emptied
- `$env:FALSIFIER_ROUND='35cf0e5'; python factory/stage-2/falsify.py mutation` -> runner exit 0, all 13 batch mutants detected
- `$env:FALSIFIER_ROUND='35cf0e5'; python factory/stage-2/falsify.py baseline` -> runner exit 0, array version returned 422 and all suites passed
- `$env:FALSIFIER_ROUND='35cf0e5-float'; python factory/stage-2/falsify.py case coerce-float-version` -> runner exit 0, 14th mutant survived all suites and failed the added probe
FINDINGS:
- R1/R5: Coercing floating-point JSON values to version text passes the tests while POST /releases accepts numeric Heron version 1.5 with HTTP 201 instead of 422. The unaltered candidate returns 422. | repro: `python factory/stage-2/falsify.py case coerce-float-version`
FILES:
- factory/stage-2/falsifier-report-35cf0e5.md
- factory/stage-2/falsify.py
