CARD: acceptance
SEAT: gate
STAGE: 1
COMMIT: 380a867dad372985585aeeed687d2cb7c08f9e42
CHECKS_COMMIT: aab3cf0713203a20cdf042a86e701f0319fa2040
VERIFIER: factory/stage-1/09-verdict-verifier.md
FALSIFIER: factory/stage-1/10-verdict-falsifier.md
CHECKS:
- verdicts name the same commit and the same checks: yes
- commit is head of stage-1/build, checks are head of stage-1/verify: yes
- commit changes only stage-1/, checks change only acceptance/: yes
- working tree clean: yes
- commit and checks merged into main without squash: yes
OPEN: none
MERGE: gate
AT: 2026-12-19T10:13:52Z
