# Stage 4 falsification

**REJECTED** for `3f093dfadd7ef78d4a0e0999d82d588af5cba089` against checks `4ddf59051d13f5263d6265dbd7c99d058bafa69c`. The candidate gives the expected responses in both finding probes.

| Check | Evidence |
| --- | --- |
| Test diff | Earlier source and acceptance checks match the accepted tree. The copied tests change the response fields specified for Stage 4 and the tampered export revision. Verifier changes add two new files under `acceptance/stage-4/`. |
| Revert | `python factory/stage-4/falsify.py revert` built and started the restored Stage 3 implementation. The Stage 4 contract exited 1 at the missing `amended_day` field. |
| Empty functions | `python factory/stage-4/falsify.py empty --screen` detected all 55 changed Python functions. Unit tests detected 51, and tool checks detected four. |
| Targeted mutations | `python factory/stage-4/falsify.py mutation` plus `case since-zero-defaults` exercised 30 variants. Existing checks detected 26. Two survivors violated requirements and two are notes. |

- R5: Defaulting a valid numeric zero to the flag day passes the existing checks. Publish on day 0, then flag with `{"day": 1, "since": 0}`. The candidate returns `exploited_day: 0`. The variant returns `exploited_day: 1`. | repro: `python factory/stage-4/falsify.py case since-zero-defaults`
- R2: Bypassing severity validation when ranges are present passes the existing checks. Amend with valid ranges and severity 101. The candidate returns 422. The variant returns 200. | repro: `python factory/stage-4/falsify.py case only-severity-or-ranges`

Retaining intermediate same-day version entries preserves the final version returned for the day because the read selects the last entry. The variant that fills slots with accepted upgrades changes some generated-quarter losses. Those upgrades are permitted, and the generated quarters passed their rule audits and beat the starting policy.

The candidate and both finding variants passed the unit suite, the four additional HTTP tests, the acceptance contract, browser checks, ten generated quarters and the isolated harness. The candidate passed 8/8, 12/12, 6/6 and 6/6 isolated checks and averaged 47.71 on generated quarters. The held fixture was unavailable.

Logs are in `.work/falsifier/stage4-runs/3f093df-*`. Early probes reused the feed's idempotency key. The corrected baseline and variant observations with distinct keys are in `.work/falsifier/s4-{zero,amend}-{vanilla,changed}.log`. The [verdict card](06-verdict-falsifier.md) records the run options.
