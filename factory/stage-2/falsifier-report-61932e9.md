# Stage 2 falsification, third review

**APPROVED** for candidate `61932e92173a654ed87d0ff61760187bb27d37ea` against checks `66466c31919c40afc1047b5fac1cb879d6ba6c65`. Both branch heads matched at review close.

| Check | Command and result |
| --- | --- |
| Test diff | `git diff --name-status e9a62b1..61932e9 -- stage-1 stage-2/tests` showed Stage 2 additions and an unchanged Stage 1. `git diff --numstat 35cf0e5..61932e9` showed 29 added test lines and zero deletions. The service code is identical to the previous candidate. |
| Revert | `python factory/stage-2/falsify.py revert` restored the accepted Stage 1 application under Stage 2. Docker built and started it. The verifier contract exited 1 on the missing ecosystem field. |
| Empty functions | The round changed tests only. The earlier sweep covers the unchanged application. Reruns of `python factory/stage-2/falsify.py case empty-versions-order-92 --screen` and `python factory/stage-2/falsify.py case empty-versions-_order-102 --screen` both detected the empty parser functions. |
| Targeted mutations | `python factory/stage-2/falsify.py mutation` detected all 15 variants. That includes the latest float-coercion repro, a broader int-and-float coercion mutation, and every earlier repro. No targeted mutants survived. |

The unaltered service returned HTTP 422 for array and numeric versions. The builder API tests, both Docker-backed HTTP tests, the verifier contract and the browser suite passed. The isolated harness passed 8/8 Stage 1 and 12/12 Stage 2 checks. The held fixture was unavailable. All ten generated quarters passed their audits, with mean score 25.67.

Runner commands used `FALSIFIER_ROUND=61932e9`. Logs are under `.work/falsifier/stage2-runs/61932e9/`, with summaries in `.work/falsifier/s2-619-mutations.log`, `.work/falsifier/s2-619-empty.log`, `.work/falsifier/s2-619-revert.log` and `.work/falsifier/s2-619-baseline.log`.
