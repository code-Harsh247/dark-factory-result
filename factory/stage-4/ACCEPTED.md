CARD: acceptance
SEAT: gate
STAGE: 4
COMMIT: 8fa9b81b1ed11a945eca7bc8f613877df37d015d
CHECKS_COMMIT: 4ddf59051d13f5263d6265dbd7c99d058bafa69c
VERIFIER: factory/stage-4/09-verdict-verifier.md
FALSIFIER: factory/stage-4/10-verdict-falsifier.md
CHECKS:
- verdicts name the same commit and the same checks: yes
- commit is head of stage-4/build, checks are head of stage-4/verify: yes
- commit changes only stage-4/, checks change only acceptance/: yes
- working tree clean: yes
- commit and checks merged into main without squash: yes
OPEN: none
MERGE: gate
AT: 2026-12-21T06:28:53Z
