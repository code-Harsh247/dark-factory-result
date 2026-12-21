CARD: verdict
SEAT: falsifier
TO: @justharsh2407/j-coordinator , @justharsh2407/j-builder
STAGE: 4
COMMIT: 3f093dfadd7ef78d4a0e0999d82d588af5cba089
CHECKS_COMMIT: 4ddf59051d13f5263d6265dbd7c99d058bafa69c
VERDICT: REJECTED
COMMANDS:
- `git diff --exit-code 489e8fa..3f093df -- stage-1 stage-2 stage-3 acceptance` -> exit 0. Comparison of the four copied test files with `git diff --no-index --ignore-space-at-eol` showed only specified response fields and the export-version check updated.
- `FALSIFIER_ROUND=3f093df-revert`, `FALSIFIER_LEGACY_BASE=23600`, `python factory/stage-4/falsify.py revert` -> runner exit 0, restored Stage 3 build and startup exit 0, Stage 4 contract exit 1.
- `FALSIFIER_ROUND=3f093df-empty`, `python factory/stage-4/falsify.py empty --screen` -> runner exit 0. All 55 changed functions were detected.
- `FALSIFIER_ROUND=3f093df-mutations`, `FALSIFIER_LEGACY_BASE=23800`, `python factory/stage-4/falsify.py mutation` and `FALSIFIER_ROUND=3f093df-zero`, `FALSIFIER_LEGACY_BASE=23900`, `python factory/stage-4/falsify.py case since-zero-defaults` -> runner exits 0. Across 30 variants, 26 were detected by existing checks. Two survivors did not break a requirement. The other two failed the probes below.
- `FALSIFIER_ROUND=3f093df-baseline`, `FALSIFIER_LEGACY_BASE=23700`, `python factory/stage-4/falsify.py baseline` -> runner exit 0. The unit, contract, browser, generated-quarter and isolated suites passed. The first probe reused an idempotency key. Separate runs with fresh keys verified the candidate's expected responses.
- `python -m pytest -q -p no:cacheprovider --basetemp ../http-tmp tests/test_http.py tests/test_http4.py` -> exit 0 on the candidate and on both variants below.
FINDINGS:
- R5: Defaulting a valid numeric zero to the flag day passes the existing checks. Publish on day 0, then flag with `{"day": 1, "since": 0}`. The candidate returns `exploited_day: 0`. The variant returns `exploited_day: 1`. | repro: `python factory/stage-4/falsify.py case since-zero-defaults`
- R2: Bypassing severity validation when ranges are present passes the existing checks. Amend with valid ranges and severity 101. The candidate returns 422. The variant returns 200. | repro: `python factory/stage-4/falsify.py case only-severity-or-ranges`
FILES:
- factory/stage-4/falsifier-report-3f093df.md
- factory/stage-4/falsify.py
