# Stage 4 rework falsification

**APPROVED** for `8fa9b81b1ed11a945eca7bc8f613877df37d015d` against checks `4ddf59051d13f5263d6265dbd7c99d058bafa69c`.

| Check | Result |
| --- | --- |
| Test diff | `git diff --numstat 3f093df..8fa9b81` shows 21 lines added to `stage-4/tests/test_stage4.py`. Earlier stages and the application and tools matched the reviewed revisions. |
| Implementation revert | `python factory/stage-4/falsify.py revert` built and started the Stage 3 implementation. The Stage 4 contract failed at missing amendment metadata. |
| Empty functions | The initial `empty --screen` run detected all 55 application and tool changes. This revision changes tests alone. |
| Targeted mutations | `python factory/stage-4/falsify.py mutation` detected 28 of 30 variants. The separate `case since-zero-defaults only-severity-or-ranges --screen` run confirmed both prior findings independently. |

Both findings in card 06 closed. The explicit zero test verifies the flag response, historical exposure, summary and replay from the journal. The amendment test requires each field to pass validation when both are supplied.

Two remaining variants stayed within the specified behavior. Keeping intermediate same-day version entries produced identical generated-quarter results and preserved end-of-day reads. Including accepted exposures in the fill step changed some losses but produced allowed upgrades, passed the rule audits and beat the starting policy.

The baseline passed 375 unit tests, four additional HTTP tests, the acceptance contract, browser checks, direct probe and all 32 isolated checks. The held fixture was unavailable. All ten generated quarters beat the starting policy and averaged 47.71.

The [verdict card](10-verdict-falsifier.md) records the commands. Logs are under `.work/falsifier/stage4-runs/8fa9b81-*`.
