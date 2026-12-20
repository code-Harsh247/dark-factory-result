# Stage 2 acceptance coverage

Checks commit `66466c31919c40afc1047b5fac1cb879d6ba6c65`.

Run `check.py STAGE2_URL RESTART_COMMAND STAGE1_URL` with disposable services. Run `dashboard.py STAGE2_URL [CHROMIUM_PATH]` with Playwright installed. Run `objective.py STAGE2_URL` with the challenge test directory on `PYTHONPATH`, then run the official isolated harness.

| Ledger | Check |
| --- | --- |
| R1 | Inherited Stage 1 checks with plain ecosystem projections, plus isolated harness and earlier-stage diff |
| R2 | Same-name four-ecosystem fleet, default plain and invalid ecosystem |
| R3 | Release/advisory/scan/exposure/upgrade shapes and sorted packages |
| R4 | Ecosystem filtered and invalid query |
| R5 | Malformed versions, reversed bounds and length limit |
| R6 | Equivalent release duplicates and differently spelled installed versions |
| R7 | Original spelling retained across all five package records |
| R8 | Numeric version ordering and plain validation |
| R9 | Metadata equivalence, prerelease rank, numeric ordering and prefix |
| R10 | Epoch, suffix ordering, validation and padded equivalence |
| R11 | Epoch, revision order, punctuation order, digit limits and equivalent spelling |
| R12 | Shared heron slots and per-deployment plain slots |
| R13 | Alias yank, missing and duplicate release errors, replay, scan and plan exclusions |
| R14 | Ownership, interval validation, replay and inclusive freeze endpoints |
| R15 | Stage 1 live export, import, plain projection, preserved response and continued writes |
| R16 | Anonymous browser load and network origin checks |
| R17 | Browser unlock, rejection, exact summary, ordered first 50, filters, refresh and row values |
| R18 | Starting-policy comparator walks the ranked exposures and applies slots and eligibility |
| R19 | Audited quarters and raw loss comparisons |
